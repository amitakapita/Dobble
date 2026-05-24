import pytest

from core.config import settings
from models.enums import GameState
from models.room import GameRoom
from services.game_logic import process_claim, start_game


@pytest.fixture(scope="function")
def started_room() -> tuple[GameRoom, str, str]:
    room, player_ids = _make_room(2)
    start_game(room)
    alice_id, bob_id = player_ids
    return room, alice_id, bob_id


def _make_room(num_players: int = settings.MIN_PLAYERS) -> tuple[GameRoom, list[str]]:
    """Helper: create a room with `num_players` pre-added players."""
    room = GameRoom("TEST1", host_name="Alice")
    player_ids = []
    names = ["Alice", "Bob", "Carol", "Dave", "Eevee", "Frank", "Garold", "Harly", "Indie"]
    for i in range(num_players):
        pid = f"player-{i}"
        room.add_player(pid, names[i])
        player_ids.append(pid)
    return room, player_ids


def find_shared_symbol(room: GameRoom, player_id: str) -> int:
    player_card = get_player_top_card(room, player_id)
    center_card = room.center_pile[-1]
    shared = set(player_card) & set(center_card)
    return shared.pop()


def get_player_top_card(room: GameRoom, player_id: str) -> list[int]:
    return room.players[player_id].pile[0]


@pytest.mark.start_game
class TestStartGame:

    @pytest.mark.parametrize("num_players", [settings.MIN_PLAYERS, settings.MAX_PLAYERS])
    def test_amount_players_required_start(self, num_players):
        """
        checks edge cases for players amount for starting game
        """
        # Arrange
        room, _ = _make_room(num_players)

        # Act
        start_game(room)

        # Assert
        assert room.state == GameState.PLAYING

    def test_amount_players_required_start_negative(self):
        """
        validates amount of players for starting game, when amount below minimum
        """
        # Arrange
        p_amount = settings.MIN_PLAYERS - 1
        room, _ = _make_room(p_amount)

        # Act & Assert
        with pytest.raises(ValueError, match="2 players"):
            start_game(room)

    @pytest.mark.parametrize("game_state", [GameState.FINISHED, GameState.PLAYING])
    def test_start_game_different_states(self, game_state):
        """
        validates that starting a game with different states returns ValueError
        """
        # Arrange
        room, _ = _make_room(num_players=settings.MIN_PLAYERS)
        room.state = game_state

        # Act & Assert
        with pytest.raises(ValueError, match="already started"):
            start_game(room)

    def test_each_player_gets_cards(self):
        """
        checks that every player gets cards
        (test_deal_cards_distributes_evenly already checks the distribution logic of cards)
        """
        # Arrange
        room, player_ids = _make_room(3)

        # Act
        start_game(room)

        # Assert
        for pid in player_ids:
            assert len(room.players[pid].pile) > 0

    def test_center_pile_has_one_card(self):
        room, _ = _make_room(2)
        start_game(room)
        assert len(room.center_pile) == 1

    def test_cannot_start_twice(self):
        room, _ = _make_room(2)
        start_game(room)
        with pytest.raises(ValueError, match="already started"):
            start_game(room)


@pytest.mark.process_claim
class TestProcessClaim:

    def test_valid_claim_succeeds(self, started_room):
        # Arrange
        room, alice_id, _ = started_room
        player_name = "Alice"
        old_player_card = get_player_top_card(room, alice_id)
        symbol = find_shared_symbol(room, alice_id)

        # Act
        result = process_claim(room, alice_id, symbol)

        # Assert
        assert result["success"] is True
        assert result["player_id"] == alice_id
        assert result["player_name"] == player_name
        assert result["symbol"] == symbol
        assert result["new_center_card"] == old_player_card
        assert room.state == GameState.PLAYING

    def test_valid_claim_increments_score(self, started_room):
        # Arrange
        room, alice_id, _ = started_room
        old_score = room.players[alice_id].score
        symbol = find_shared_symbol(room, alice_id)

        # Act
        process_claim(room, alice_id, symbol)

        # Assert
        assert room.players[alice_id].score == old_score + 1

    def test_invalid_symbol_returns_failure(self, started_room):
        # Arrange
        room, alice_id, _ = started_room

        # Act
        result = process_claim(room, alice_id, symbol=9999)

        # Assert
        assert result["success"] is False
        assert result["reason"] and "not shared" in result["reason"]

    def test_valid_claim_advances_center_card(self, started_room):
        # Arrange
        room, alice_id, _ = started_room
        old_center_card = room.center_pile[-1]
        center_cards_amount = len(room.center_pile)
        alice_card = room.players[alice_id].pile[0]
        symbol = find_shared_symbol(room, alice_id)

        # Act
        process_claim(room, alice_id, symbol)

        # Assert
        assert len(room.center_pile) == center_cards_amount + 1
        assert room.center_pile[-1] != old_center_card
        assert room.center_pile[-1] == alice_card

    def test_game_over_when_win(self, started_room):
        # Arrange
        room, alice_id, _ = started_room
        # Drain alice's pile to 1 card manually
        room.players[alice_id].pile = room.players[alice_id].pile[:1]
        symbol = find_shared_symbol(room, alice_id)

        # Act
        result = process_claim(room, alice_id, symbol)

        # Assert
        assert result.get("game_over") is True
        assert room.state == GameState.FINISHED
        assert result["winner"] == "Alice"

    @pytest.mark.parametrize("game_state", [GameState.FINISHED, GameState.WAITING])
    def test_claim_if_not_playing(self, started_room, game_state):
        # Arrange
        room, alice_id, _ = started_room
        symbol = find_shared_symbol(room, alice_id)
        room.state = game_state

        # Act & Assert
        with pytest.raises(ValueError, match="not in progress"):
            process_claim(room, alice_id, symbol)

    def test_claim_with_unknown_player(self, started_room):
        # Arrange
        room, alice_id, _ = started_room
        symbol = find_shared_symbol(room, alice_id)

        # Act & Assert
        with pytest.raises(ValueError, match="Unknown player"):
            process_claim(room, "nonexistent-player", symbol)

    def test_claim_player_has_no_cards(self, started_room):
        # Arrange
        room, alice_id, _ = started_room
        symbol = find_shared_symbol(room, alice_id)
        del room.players[alice_id].pile[:]

        # Act & Assert
        with pytest.raises(ValueError, match="no cards"):
            process_claim(room, alice_id, symbol)

    def test_claim_no_center_card(self, started_room):
        # Arrange
        room, alice_id, _ = started_room
        symbol = find_shared_symbol(room, alice_id)
        del room.center_pile[:]

        # Act & Assert
        with pytest.raises(ValueError, match="No center card"):
            process_claim(room, alice_id, symbol)
