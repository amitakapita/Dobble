import random

from core.config import settings


def generate_dobble_deck() -> list[list[int]]:
    """
    Generate a valid Dobble deck using a finite projective plane of order n.

    Properties:
      - Every card has exactly (n + 1) symbols.
      - Any two cards share exactly one symbol.
      - Total cards: n² + n + 1  (trimmed to CARDS_IN_DECK = 55).

    With n=7: 57 theoretical cards, 55 used, 8 symbols each.
    Symbol IDs are plain integers (0-indexed); the client maps them to images.
    """
    n = settings.DOBBLE_ORDER
    cards: list[list[int]] = []

    # Card 0: symbols 0..n
    cards.append(list(range(n + 1)))

    for i in range(n):
        card = [0]
        for j in range(n):
            card.append(n + 2 + i * n + j)
        cards.append(card)

    for i in range(n):
        for j in range(n):
            card = [i + 1]
            for m in range(n):
                val = (n + 1 + n * m + (i * m + j) % n + 1)
                card.append(val)
            cards.append(card)

    deck = cards[: settings.CARDS_IN_DECK]
    random.shuffle(deck)
    for card in deck:
        random.shuffle(card)
    return deck


def deal_cards(
    deck: list[list[int]], num_players: int
) -> tuple[list[list[int]], list[list[list[int]]]]:
    """
    Split a deck into:
      - center_pile: one face-up card to start
      - player_piles: evenly distributed remaining cards, one list per player

    Returns (center_pile, player_piles).
    """
    deck = deck[:]  # don't mutate the original
    center_pile = [deck.pop()]
    per_player = len(deck) // num_players
    player_piles = [
        [deck.pop() for _ in range(per_player)] for _ in range(num_players)
    ]
    return center_pile, player_piles
