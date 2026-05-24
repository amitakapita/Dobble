"""
Pure game logic — no FastAPI, no HTTP, no WebSocket.
All functions take a GameRoom and return plain data dicts.
Easy to unit-test in isolation.
"""

from models.enums import GameState
from models.room import GameRoom
from services.deck import deal_cards, generate_dobble_deck
from core.config import settings


def start_game(room: GameRoom) -> None:
    """
    Shuffle and deal the deck, assign piles to players, transition to PLAYING.
    Raises ValueError for invalid pre-conditions.
    """
    if room.state != GameState.WAITING:
        raise ValueError("Game has already started")
    if len(room.players) < settings.MIN_PLAYERS:
        raise ValueError(f"Need at least {settings.MIN_PLAYERS} players to start")
    if len(room.players) > settings.MAX_PLAYERS:
        raise ValueError(f"Need at most {settings.MAX_PLAYERS} players to start")

    deck = generate_dobble_deck()
    center_pile, player_piles = deal_cards(deck, len(room.players))

    room.center_pile = center_pile

    for player, pile in zip(room.players.values(), player_piles):
        player.pile = pile
        player.score = 0

    room.state = GameState.PLAYING


def process_claim(room: GameRoom, player_id: str, symbol: int) -> dict:
    """
    Validate and apply a player's claim that `symbol` matches their top card
    with the current center card.

    Returns a result dict describing what happened.
    Raises ValueError if the action is illegal.
    """
    if room.state != GameState.PLAYING:
        raise ValueError("Game is not in progress")

    player = room.players.get(player_id)
    if not player:
        raise ValueError("Unknown player")
    if not player.pile:
        raise ValueError("You have no cards left")
    if not room.center_pile:
        raise ValueError("No center card on the table")

    player_card = player.pile[0]
    center_card = room.center_pile[-1]

    if symbol not in player_card or symbol not in center_card:
        return {
            "success": False,
            "reason": "That symbol is not shared between your card and the center card",
        }

    # Valid match — move the player's top card to the center pile
    room.center_pile.append(player.pile.pop(0))
    player.score += 1

    result: dict = {
        "success": True,
        "player_id": player_id,
        "player_name": player.name,
        "symbol": symbol,
        "new_center_card": room.center_pile[-1],
    }

    # Win condition: player exhausted their pile
    if not player.pile:
        room.state = GameState.FINISHED
        result["game_over"] = True
        result["winner"] = player.name
        result["final_scores"] = {
            p.name: p.score for p in room.players.values()
        }

    return result
