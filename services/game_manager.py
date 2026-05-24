import json
import uuid

from core.config import settings
from models.enums import GameState
from models.room import GameRoom
from services.redis_client import get_from_cache, set_to_cache


class GameManager:
    """
    Singleton registry of all active GameRoom objects.
    One instance lives for the lifetime of the server process.

    For multi-process deployments, replace the in-memory dict
    with a Redis-backed store and serialize GameRoom state to JSON.
    """

    def __init__(self):
        self.rooms: dict[str, GameRoom] = {}

    # ------------------------------------------------------------------
    # Room lifecycle
    # ------------------------------------------------------------------

    def create_room(self, host_name: str) -> GameRoom:
        room_id = self._unique_room_id()
        room = GameRoom(room_id, host_name, max_players=settings.MAX_PLAYERS)
        self.rooms[room_id] = room

        set_to_cache(room_id, json.dumps(room.to_dict()))
        return room

    def get_room(self, room_id: str) -> GameRoom | None:
        cached_room = get_from_cache(room_id)
        if cached_room:
            return json.loads(cached_room)

        return self.rooms.get(room_id.upper())

    def list_open_rooms(self) -> list[dict]:
        """Return summary dicts for all rooms still accepting players."""
        return [
            {
                "room_id": r.room_id,
                "host": r.host_name,
                "state": r.state,
                "player_count": len(r.players),
                "max_players": r.max_players,
            }
            for r in self.rooms.values()
            if r.state == GameState.WAITING
        ]

    def cleanup_finished_rooms(self) -> int:
        """Remove finished rooms with no active connections. Returns count removed."""
        to_delete = [
            rid
            for rid, r in self.rooms.items()
            if r.state == GameState.FINISHED and not r.connections
        ]
        for rid in to_delete:
            del self.rooms[rid]
        return len(to_delete)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _unique_room_id(self) -> str:
        while True:
            room_id = uuid.uuid4().hex[:6].upper()
            if room_id not in self.rooms:
                return room_id
