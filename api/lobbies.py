import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from core.dependencies import get_manager, get_room
from services.game_manager import GameManager
from services.game_logic import start_game

router = APIRouter(prefix="/lobbies", tags=["lobbies"])


# ------------------------------------------------------------------
# Request / Response schemas
# ------------------------------------------------------------------

class CreateLobbyRequest(BaseModel):
    host_name: str

class JoinLobbyRequest(BaseModel):
    room_id: str
    player_name: str


# ------------------------------------------------------------------
# Endpoints
# ------------------------------------------------------------------

@router.get("/")
def list_lobbies(manager: GameManager = Depends(get_manager)):
    """Return all lobbies that are still open for players to join."""
    return manager.list_open_rooms()


@router.post("/")
def create_lobby(
    req: CreateLobbyRequest,
    manager: GameManager = Depends(get_manager),
):
    """Create a new lobby. The caller becomes the host."""
    room = manager.create_room(req.host_name)
    player_id = str(uuid.uuid4())
    room.add_player(player_id, req.host_name)
    manager.save_room(room)
    manager.register_as_open(room)
    return {
        "room_id": room.room_id,
        "player_id": player_id,
        "message": f"Room {room.room_id} created — share this code with friends!",
    }


@router.post("/join")
def join_lobby(
    req: JoinLobbyRequest,
    manager: GameManager = Depends(get_manager),
):
    """Join an existing lobby by its room code."""
    room = get_room(req.room_id, manager)
    player_id = str(uuid.uuid4())
    try:
        room.add_player(player_id, req.player_name)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    manager.save_room(room)
    return {
        "room_id": room.room_id,
        "player_id": player_id,
        "players": [p.to_dict() for p in room.players.values()],
    }


@router.post("/{room_id}/start")
def start_lobby(
    room_id: str,
    player_id: str,
    manager: GameManager = Depends(get_manager),
):
    """Host starts the game. Only the host's player_id is accepted."""
    room = get_room(room_id, manager)

    host = next(
        (p for p in room.players.values() if p.name == room.host_name), None
    )
    if not host or host.player_id != player_id:
        raise HTTPException(status_code=403, detail="Only the host can start the game")

    try:
        start_game(room)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    manager.save_room(room)
    manager.mark_room_started(room_id)

    return {"status": "started", "room_id": room.room_id}
