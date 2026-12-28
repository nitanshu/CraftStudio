"""Combined router for Video Critic & Prompt Fixer."""
from fastapi import APIRouter

from critic_and_fixer.prompt_fixer import router as prompt_fixer_router
from critic_and_fixer.video_critic import router as video_critic_router

router = APIRouter(tags=["critic_and_fixer"])
router.include_router(video_critic_router)
router.include_router(prompt_fixer_router)
