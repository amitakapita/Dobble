import json

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from core.dependencies import get_manager
from core.error_handlers import ws_error
from core.exceptions import RedisUnavailableError
from services.game_logic import process_claim, start_game

router = APIRouter(tags=["websocket"])
manager = get_manager()


@router.websocket("/ws/{room_id}/{player_id}")
async def websocket_endpoint(ws: WebSocket, room_id: str, player_id: str):
    try:
        room = manager.get_room(room_id)
    except RedisUnavailableError:
        await ws.accept()
        await ws_error(ws, "storage_unavailable", "Storage unavailable — could not load room.", close=True)
        return

    if not room or player_id not in room.players:
        await ws.close(code=4004, reason="Invalid room or player ID")
        return

    await ws.accept()
    manager.register_connection(room_id, player_id, ws)
    room.connections[player_id] = ws

    player = room.players[player_id]

    await ws.send_text(json.dumps({
        "type": "state_update",
        "data": room.to_client_dict(for_player_id=player_id),
    }))

    await room.broadcast(
        {"type": "player_joined", "player": player.to_dict()},
        exclude=player_id,
    )

    try:
        while True:
            raw = await ws.receive_text()
            try:
                room = manager.get_room(room_id)
            except RedisUnavailableError:
                await ws_error(
                    ws,
                    "storage_unavailable",
                    "Storage unavailable — could not load room.",
                    close=True)
                break
            if not room:
                await ws.send_text(json.dumps({"type": "error", "detail": "Room no longer exists"}))
                break
            await _handle_message(ws, room, player_id, raw)

    except WebSocketDisconnect:
        manager.unregister_connection(room_id, player_id)
        try:
            room = manager.get_room(room_id)
            if room:
                room.remove_player(player_id)
                manager.save_room(room)
        except RedisUnavailableError:
            pass  # best-effort on disconnect — connection is already gone
        await room.broadcast({"type": "player_left", "player_name": player.name})


async def _handle_message(ws: WebSocket, room, player_id: str, raw: str):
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

    try:
        manager.save_room(room)
        manager.mark_room_started(room.room_id)
    except RedisUnavailableError:
        await ws_error(ws, "storage_unavailable", "Storage unavailable — could not load room.", close=True)
        return

    for pid in list(room.connections):
        await room.send_to(pid, {
            "type": "game_started",
            "data": room.to_client_dict(for_player_id=pid),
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

    try:
        manager.save_room(room)
    except RedisUnavailableError:
        await ws_error(ws, "storage_unavailable", "Storage unavailable — could not load room.", close=True)
        return

    await room.broadcast({"type": "claim_result", "data": result})

    if result.get("game_over"):
        await room.broadcast({"type": "game_over", "data": result})
        try:
            manager.cleanup_room(room.room_id)
        except RedisUnavailableError:
            pass  # game is over regardless — best effort cleanup
    else:
        await room.broadcast_state()
