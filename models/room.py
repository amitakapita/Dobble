import json
from typing import Optional

from fastapi import WebSocket

from core.config import settings
from models.enums import GameState
from models.player import Player


class GameRoom:
    def __init__(self, room_id: str, host_name: str, max_players: int = settings.MAX_PLAYERS):
        self.room_id = room_id
        self.host_name = host_name
        self.max_players = max_players
        self.state: GameState = GameState.WAITING
        self.players: dict[str, Player] = {}          # player_id → Player
        self.connections: dict[str, WebSocket] = {}   # player_id → WebSocket
        self.center_pile: list[list[int]] = []        # face-up cards in the middle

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
    # State snapshot (each player gets a personalised view)
    # ------------------------------------------------------------------

    def to_dict(self, for_player_id: Optional[str] = None) -> dict:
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
    # WebSocket broadcasting (kept here because it needs the connections dict)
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
        """Send each player their personalised state snapshot."""
        for pid in list(self.connections):
            await self.send_to(pid, {
                "type": "state_update",
                "data": self.to_dict(for_player_id=pid),
            })
