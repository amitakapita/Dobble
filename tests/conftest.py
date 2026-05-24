import pytest

from services.deck import generate_dobble_deck


@pytest.fixture(scope="session")
def deck():
    return generate_dobble_deck()
