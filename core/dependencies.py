from fastapi import HTTPException

from services.game_manager import GameManager

# Single GameManager instance shared across the whole application lifetime
_manager = GameManager()


def get_manager() -> GameManager:
    """FastAPI dependency — injects the GameManager into any endpoint that needs it."""
    return _manager


def get_room(room_id: str, manager: GameManager = None):
    """
    Convenience dependency that resolves a room_id to a GameRoom,
    raising 404 automatically if it doesn't exist.

    Usage in an endpoint:
        def my_endpoint(room_id: str, manager=Depends(get_manager)):
            room = get_room(room_id, manager)
    """
    if manager is None:
        manager = _manager
    room = manager.rooms.get(room_id.upper())
    if not room:
        raise HTTPException(status_code=404, detail=f"Room '{room_id}' not found")
    return room
