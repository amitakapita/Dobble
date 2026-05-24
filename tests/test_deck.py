from random import randint

import pytest

from core.config import settings
from services.deck import deal_cards

@pytest.mark.deck
def test_deck_length(deck):
    # Assert
    assert len(deck) == settings.CARDS_IN_DECK, f"Deck has {len(deck)} cards, expected {settings.CARDS_IN_DECK}"

@pytest.mark.deck
def test_symbols_per_card(deck):
    # Assert
    for card in deck:
        assert len(card) == settings.SYMBOLS_PER_CARD, \
            f"Card has {len(card)} symbols, expected {settings.SYMBOLS_PER_CARD}"

@pytest.mark.deck
def test_any_two_cards_share_exactly_one_symbol(deck):
    # Act & Assert
    for i, card_a in enumerate(deck):
        for card_b in deck[i + 1:]:
            shared = set(card_a) & set(card_b)
            assert len(shared) == 1, \
                f"Cards {card_a} and {card_b} share {len(shared)} symbols, expected 1"

@pytest.mark.deal_cards
def test_deal_cards_distributes_evenly(deck):
    # Arrange
    num_players = randint(settings.MIN_PLAYERS, settings.MAX_PLAYERS)

    # Act
    center, piles = deal_cards(deck, num_players=num_players)

    # Assert
    assert len(center) == 1
    assert len(piles) == num_players
    per_player = len(piles[0])
    for pile in piles:
        assert len(pile) == per_player
