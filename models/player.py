from typing import Optional
from fastapi import WebSocket


class Player:
    def __init__(self, player_id: str, name: str):
        self.player_id = player_id
        self.name = name
        self.score: int = 0
        self.pile: list[list[int]] = []   # cards remaining; pile[0] is the top card
        self.ws: Optional[WebSocket] = None

    @property
    def top_card(self) -> Optional[list[int]]:
        return self.pile[0] if self.pile else None

    @property
    def cards_remaining(self) -> int:
        return len(self.pile)

    def to_dict(self, include_top_card: bool = False) -> dict:
        data = {
            "player_id": self.player_id,
            "name": self.name,
            "score": self.score,
            "cards_remaining": self.cards_remaining,
        }
        if include_top_card:
            data["top_card"] = self.top_card
        return data
