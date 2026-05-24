# Dobble Online — FastAPI Server

## Setup

```bash
pip install -r requirements.txt
uvicorn main:app --reload
```

Interactive API docs → http://localhost:8000/docs

---

## Directory structure

```
dobble_server/
├── main.py                  # Creates the FastAPI app, mounts router. Nothing else.
├── pytest.ini
├── README.md
├── requirements.txt****
│
├── core/
│   ├── config.py            # All settings (MAX_PLAYERS, DOBBLE_ORDER, etc.)
│   └── dependencies.py      # FastAPI Depends() helpers — injects GameManager
│
├── models/                  # Pure data — no business logic, no HTTP
│   ├── enums.py             # GameState
│   ├── player.py            # Player dataclass
│   └── room.py              # GameRoom: state + WebSocket broadcast helpers
│
├── services/                # Business logic — no FastAPI, fully unit-testable
│   ├── deck.py              # Dobble deck generation (projective plane math)
│   ├── game_logic.py        # start_game(), process_claim(), win condition
│   └── game_manager.py      # Registry of all active GameRoom objects
│
├── api/                     # FastAPI-specific code only
│   ├── router.py            # Mounts lobbies + websocket routers
│   ├── lobbies.py           # HTTP: GET/POST /lobbies, POST /lobbies/join, start
│   └── websocket.py         # WS /ws/{room_id}/{player_id}
│
└── tests/
    ├── __init__.py
    ├── conftest.py            # Test fixtures
    ├── test_deck.py
    └── test_game_logic.py
```

**The rule**: each layer only imports from layers *below* it.
`api` → `services` → `models` → (nothing).
`core` can be imported by anyone.

---

## HTTP Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/lobbies/` | List open lobbies |
| POST | `/lobbies/` | Create a lobby → `room_id`, `player_id` |
| POST | `/lobbies/join` | Join by room code → `player_id` |
| POST | `/lobbies/{room_id}/start?player_id=...` | Host starts the game |

---

## WebSocket

Connect to `ws://localhost:8000/ws/{room_id}/{player_id}`

### Send

```json
{ "action": "start" }
{ "action": "claim", "symbol": 5 }
{ "action": "ping" }
```

### Receive

| type | when |
|------|------|
| `state_update` | on connect + after every claim |
| `game_started` | host started — your personalised initial state |
| `player_joined` / `player_left` | lobby events |
| `claim_result` | someone made a claim (valid or not) |
| `game_over` | a player won — includes final scores |
| `pong` | response to ping |
| `error` | bad input |

---

## Running tests

```bash
pytest tests/ -v
```

---

## Scaling beyond a single process

The `GameManager` stores rooms in a plain Python dict — one process only.
To run multiple workers (`uvicorn --workers 4`):
- Move `rooms` to **Redis** (serialize `GameRoom` to JSON)
- Use Redis Pub/Sub for cross-worker WebSocket broadcasts
- Replace the `_manager` singleton in `dependencies.py` with a Redis-backed class
