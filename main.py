from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.router import router
from core.config import settings
from core.error_handlers import handle_redis_error, handle_room_not_found
from core.exceptions import RedisUnavailableError, RoomNotFoundError

app = FastAPI(
    title=settings.APP_TITLE,
    description="Real-time multiplayer Dobble game server",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)

app.add_exception_handler(RedisUnavailableError, handle_redis_error)
app.add_exception_handler(RoomNotFoundError, handle_room_not_found)
