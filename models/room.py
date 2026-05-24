import json
from typing import Optional

from fastapi import WebSocket

from core.config import settings
from models.enums import GameState
from models.player import Player


class GameRoom:
    """
    Represents one game session.

    SERIALIZABLE state (persisted in Redis):
        room_id, host_name, max_players, state, center_pile, players

    NON-SERIALIZABLE state (process-local, lives only in memory):
        connections  — WebSocket objects can't cross process boundaries.
                       GameManager keeps these in a separate in-memory dict,
                       so Redis never sees them.
    """

    def __init__(
        self,
        room_id: str,
        host_name: str,
        max_players: int = settings.MAX_PLAYERS,
    ):
        self.room_id = room_id
        self.host_name = host_name
        self.max_players = max_players
        self.state: GameState = GameState.WAITING
        self.players: dict[str, Player] = {}        # player_id → Player
        self.connections: dict[str, WebSocket] = {} # player_id → WebSocket  (NOT persisted)
        self.center_pile: list[list[int]] = []      # face-up cards in the middle

    # ------------------------------------------------------------------
    # Player management
    # ------------------------------------------------------------------

    def add_player(self, player_id: str, name: str) -> Player:
        if self.state != GameState.WAITING:
            raise ValueError("Game already started")
        if len(self.players) >= self.max_players:
            raise ValueError("Room is full")
        if any(p.name == name for p in self.players.values()):
            raise ValueError(f"Name '{name}' is already taken in this room")
        player = Player(player_id, name)
        self.players[player_id] = player
        return player

    def remove_player(self, player_id: str) -> Optional[Player]:
        self.connections.pop(player_id, None)
        return self.players.pop(player_id, None)

    # ------------------------------------------------------------------
    # Serialization — two separate views of the room's data
    # ------------------------------------------------------------------

    def to_redis_dict(self) -> dict:
        """
        Full state snapshot for Redis persistence.
        Includes everything needed to fully reconstruct this room later,
        including max_players and each player's full pile.
        Does NOT include WebSocket connections — those are process-local.
        """
        return {
            "room_id": self.room_id,
            "host_name": self.host_name,
            "max_players": self.max_players,
            "state": self.state.value,          # store the raw string, not the enum object
            "center_pile": self.center_pile,
            "players": {
                pid: {
                    "player_id": p.player_id,
                    "name": p.name,
                    "score": p.score,
                    "pile": p.pile,             # full pile needed to resume a game
                }
                for pid, p in self.players.items()
            },
        }

    @classmethod
    def from_redis_dict(cls, data: dict) -> "GameRoom":
        """
        Reconstruct a GameRoom from a Redis snapshot.
        Called by GameManager every time an endpoint fetches a room.
        The connections dict starts empty — players re-attach their
        WebSockets when they reconnect.
        """
        room = cls(
            room_id=data["room_id"],
            host_name=data["host_name"],
            max_players=data["max_players"],
        )
        room.state = GameState(data["state"])
        room.center_pile = data["center_pile"]

        for pid, pdata in data["players"].items():
            player = Player(pdata["player_id"], pdata["name"])
            player.score = pdata["score"]
            player.pile = pdata["pile"]
            room.players[pid] = player

        # connections is intentionally left empty here —
        # live WebSocket handles are re-registered by the WS endpoint on reconnect
        return room

    def to_client_dict(self, for_player_id: Optional[str] = None) -> dict:
        """
        Minimal snapshot sent to clients over WebSocket.
        Only the requesting player sees their own top_card.
        Never includes the full pile (that would let clients cheat).
        """
        return {
            "room_id": self.room_id,
            "state": self.state,
            "host": self.host_name,
            "center_card": self.center_pile[-1] if self.center_pile else None,
            "players": [
                p.to_dict(include_top_card=(p.player_id == for_player_id))
                for p in self.players.values()
            ],
        }

    # ------------------------------------------------------------------
    # WebSocket broadcasting
    # Connections live here because broadcast() is tightly coupled to them.
    # GameManager re-attaches connections after loading a room from Redis.
    # ------------------------------------------------------------------

    async def broadcast(self, message: dict, exclude: Optional[str] = None):
        """Send a message to every connected player in this room."""
        dead: list[str] = []
        for pid, ws in self.connections.items():
            if pid == exclude:
                continue
            try:
                await ws.send_text(json.dumps(message))
            except Exception:
                dead.append(pid)
        for pid in dead:
            self.connections.pop(pid, None)

    async def send_to(self, player_id: str, message: dict):
        """Send a message to one specific player."""
        ws = self.connections.get(player_id)
        if ws:
            try:
                await ws.send_text(json.dumps(message))
            except Exception:
                self.connections.pop(player_id, None)

    async def broadcast_state(self):
        """Send each player their personalised client snapshot."""
        for pid in list(self.connections):
            await self.send_to(pid, {
                "type": "state_update",
                "data": self.to_client_dict(for_player_id=pid),
            })
