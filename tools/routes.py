"""Combined router for Creator Media Tools."""
from fastapi import APIRouter

from tools.ai_voice import router as ai_voice_router
from tools.auto_captioner import router as auto_captioner_router
from tools.ratio_converter import router as ratio_converter_router

router = APIRouter(tags=["tools"])
router.include_router(auto_captioner_router)
router.include_router(ratio_converter_router)
router.include_router(ai_voice_router)

