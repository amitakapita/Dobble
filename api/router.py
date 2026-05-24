from fastapi import APIRouter

from api.lobbies import router as lobbies_router
from api.websocket import router as ws_router

router = APIRouter()

router.include_router(lobbies_router)
router.include_router(ws_router)
