import json
import uuid

from core.config import settings
from models.enums import GameState
from models.room import GameRoom
from services.redis_client import get_from_cache, set_to_cache, delete_from_cache, scan_keys

# Redis key conventions:
#   room:{ROOM_ID}          → full serialized GameRoom state (JSON)
#   rooms:open              → Redis Set of room_ids that are still WAITING
#
# Why a separate "rooms:open" set?
#   list_open_rooms() needs to find all open rooms without scanning every key
#   in Redis. A Redis Set gives us O(1) add/remove and O(n) iteration over
#   only the open rooms — no full-keyspace scan needed.

ROOM_KEY = "room:{}"           # room:ABC123
OPEN_ROOMS_KEY = "rooms:open"  # Redis Set of open room IDs
ROOM_TTL = 60 * 60 * 6        # 6 hours — rooms auto-expire from Redis


class GameManager:
    """
    Manages all active GameRoom objects, with Redis as the source of truth
    for game state and an in-process dict for live WebSocket connections.

    Why split?
    - Redis stores: room config, player data, card piles, scores, game state.
      This survives process restarts and works across multiple workers.
    - In-memory stores: WebSocket connections. These are OS-level file
      descriptors — they physically cannot be shared across processes.

    Flow for every mutating operation (add_player, start_game, claim, etc.):
      1. Load room from Redis       → get_room()
      2. Re-attach connections      → done automatically inside get_room()
      3. Mutate the room object     → caller does this
      4. Save room back to Redis    → save_room()
    """

    def __init__(self):
        # Holds live WebSocket connections only.
        # Shape: { room_id: { player_id: WebSocket } }
        # This dict is process-local and never touches Redis.
        self._connections: dict[str, dict] = {}

    # ------------------------------------------------------------------
    # Room lifecycle
    # ------------------------------------------------------------------

    def create_room(self, host_name: str) -> GameRoom:
        room_id = self._unique_room_id()
        room = GameRoom(room_id, host_name, max_players=settings.MAX_PLAYERS)

        self._save_room(room)

        # Register as open so list_open_rooms() can find it cheaply
        set_to_cache(OPEN_ROOMS_KEY, room_id, is_set_member=True)

        return room

    def get_room(self, room_id: str) -> GameRoom | None:
        """
        Load a room from Redis and re-attach any live connections
        that belong to this process.
        Returns None if the room doesn't exist.
        """
        room_id = room_id.upper()
        raw = get_from_cache(ROOM_KEY.format(room_id))
        if not raw:
            return None

        room = GameRoom.from_redis_dict(json.loads(raw))

        # Re-attach any WebSocket connections this process holds for this room.
        # Other processes have their own connections for their own clients.
        room.connections = self._connections.get(room_id, {})

        return room

    def save_room(self, room: GameRoom) -> None:
        """
        Persist the room's current state to Redis.
        Must be called after every mutation (add_player, deal cards, claim, etc.).
        """
        self._save_room(room)

    def register_connection(self, room_id: str, player_id: str, ws) -> None:
        """
        Store a live WebSocket in the process-local connections dict.
        Called from the WebSocket endpoint right after ws.accept().
        """
        self._connections.setdefault(room_id.upper(), {})[player_id] = ws

    def unregister_connection(self, room_id: str, player_id: str) -> None:
        """
        Remove a WebSocket from the local dict on disconnect.
        """
        room_id = room_id.upper()
        if room_id in self._connections:
            self._connections[room_id].pop(player_id, None)
            if not self._connections[room_id]:
                del self._connections[room_id]

    def list_open_rooms(self) -> list[dict]:
        """
        Return summary dicts for all rooms still accepting players.
        Uses the rooms:open Redis Set — no full keyspace scan.
        """
        open_ids = scan_keys(OPEN_ROOMS_KEY)  # members of the Set
        result = []
        for room_id in open_ids:
            raw = get_from_cache(ROOM_KEY.format(room_id))
            if not raw:
                continue  # expired between the scan and the fetch — skip silently
            data = json.loads(raw)
            if data.get("state") == GameState.WAITING.value:
                result.append({
                    "room_id": data["room_id"],
                    "host": data["host_name"],
                    "state": data["state"],
                    "player_count": len(data["players"]),
                    "max_players": data["max_players"],
                })
        return result

    def cleanup_room(self, room_id: str) -> None:
        """
        Delete a finished room from Redis and remove it from the open set.
        Called after game_over is broadcast.
        """
        room_id = room_id.upper()
        delete_from_cache(ROOM_KEY.format(room_id))
        # Remove from open set (safe to call even if it wasn't there)
        set_to_cache(OPEN_ROOMS_KEY, room_id, remove_from_set=True)
        self._connections.pop(room_id, None)

    def mark_room_started(self, room_id: str) -> None:
        """Remove from the open-rooms set once a game starts."""
        set_to_cache(OPEN_ROOMS_KEY, room_id.upper(), remove_from_set=True)

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _save_room(self, room: GameRoom) -> None:
        key = ROOM_KEY.format(room.room_id)
        set_to_cache(key, json.dumps(room.to_redis_dict()), ttl_seconds=ROOM_TTL)

    def _unique_room_id(self) -> str:
        """Generate a room ID that doesn't already exist in Redis."""
        while True:
            room_id = uuid.uuid4().hex[:6].upper()
            if not get_from_cache(ROOM_KEY.format(room_id)):
                return room_id
