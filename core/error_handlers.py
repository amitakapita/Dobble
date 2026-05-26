# core/error_handlers.py
import json
from fastapi import Request, WebSocket
from fastapi.responses import JSONResponse
from core.exceptions import RedisUnavailableError, RoomNotFoundError

# ---- HTTP handlers — registered in main.py ----

async def handle_redis_error(request: Request, exc: RedisUnavailableError):
    return JSONResponse(status_code=503, content={
        "detail": "Storage is temporarily unavailable. Please try again shortly."
    })

async def handle_room_not_found(request: Request, exc: RoomNotFoundError):
    return JSONResponse(status_code=404, content={"detail": str(exc)})

# ---- WebSocket helpers — called explicitly in websocket.py ----

async def ws_error(ws: WebSocket, code: str, detail: str, close: bool = False):
    """Send a structured error message over a WebSocket connection."""
    await ws.send_text(json.dumps({
        "type": "error",
        "code": code,
        "detail": detail,
    }))
    if close:
        await ws.close(code=1011)