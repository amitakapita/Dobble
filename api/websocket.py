import json

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from core.dependencies import get_manager
from services.game_logic import process_claim, start_game

router = APIRouter(tags=["websocket"])
manager = get_manager()


@router.websocket("/ws/{room_id}/{player_id}")
async def websocket_endpoint(ws: WebSocket, room_id: str, player_id: str):
    """
    Persistent WebSocket connection for one player in one room.

    Incoming actions:
        {"action": "start"}                   — host starts the game
        {"action": "claim", "symbol": <int>}  — player claims a symbol match
        {"action": "ping"}                    — keep-alive

    Outgoing message types:
        state_update, game_started, player_joined, player_left,
        claim_result, game_over, pong, error
    """
    room = manager.get_room(room_id)
    if not room or player_id not in room.players:
        await ws.close(code=4004, reason="Invalid room or player ID")
        return

    await ws.accept()
    room.connections[player_id] = ws
    player = room.players[player_id]

    # Send current state to the freshly connected player
    await ws.send_text(json.dumps({
        "type": "state_update",
        "data": room.to_dict(for_player_id=player_id),
    }))

    # Tell everyone else someone joined
    await room.broadcast(
        {"type": "player_joined", "player": player.to_dict()},
        exclude=player_id,
    )

    try:
        while True:
            raw = await ws.receive_text()
            await _handle_message(ws, room, player_id, raw)

    except WebSocketDisconnect:
        room.remove_player(player_id)
        await room.broadcast({
            "type": "player_left",
            "player_name": player.name,
        })


async def _handle_message(ws: WebSocket, room, player_id: str, raw: str):
    """Parse and dispatch a single incoming WebSocket message."""
    try:
        msg = json.loads(raw)
    except json.JSONDecodeError:
        await ws.send_text(json.dumps({"type": "error", "detail": "Invalid JSON"}))
        return

    action = msg.get("action")

    if action == "ping":
        await ws.send_text(json.dumps({"type": "pong"}))

    elif action == "start":
        await _handle_start(ws, room, player_id)

    elif action == "claim":
        await _handle_claim(ws, room, player_id, msg)

    else:
        await ws.send_text(json.dumps({
            "type": "error",
            "detail": f"Unknown action '{action}'",
        }))


async def _handle_start(ws: WebSocket, room, player_id: str):
    player = room.players[player_id]
    if player.name != room.host_name:
        await ws.send_text(json.dumps({"type": "error", "detail": "Only the host can start"}))
        return
    try:
        start_game(room)
    except ValueError as e:
        await ws.send_text(json.dumps({"type": "error", "detail": str(e)}))
        return

    # Each player receives a personalised game_started with their own top card
    for pid in list(room.connections):
        await room.send_to(pid, {
            "type": "game_started",
            "data": room.to_dict(for_player_id=pid),
        })


async def _handle_claim(ws: WebSocket, room, player_id: str, msg: dict):
    symbol = msg.get("symbol")
    if symbol is None:
        await ws.send_text(json.dumps({"type": "error", "detail": "Missing 'symbol' field"}))
        return

    try:
        result = process_claim(room, player_id, int(symbol))
    except ValueError as e:
        await ws.send_text(json.dumps({"type": "error", "detail": str(e)}))
        return

    await room.broadcast({"type": "claim_result", "data": result})

    if result.get("game_over"):
        await room.broadcast({"type": "game_over", "data": result})
        manager.cleanup_finished_rooms()
    else:
        await room.broadcast_state()
