"""Сборка всех API-роутеров в один router."""

from fastapi import APIRouter

from app.api.decode_routes import router as decode_router
from app.api.file_routes import router as file_router
from app.api.test_ui_routes import router as test_ui_router


router = APIRouter()
router.include_router(decode_router)
router.include_router(file_router)
router.include_router(test_ui_router)
