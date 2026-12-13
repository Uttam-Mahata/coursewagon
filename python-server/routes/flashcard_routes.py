"""FastAPI routes for topic flashcards and SM-2 spaced repetition reviews."""

import logging
from typing import Literal, Optional

from fastapi import APIRouter, Body, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from extensions import get_db
from middleware.auth_middleware import get_current_user_id
from services.flashcard_service import (
    get_due_flashcards,
    get_or_generate_flashcards,
    record_review,
)
from utils.byok_helper import get_user_gemini_key, get_user_llm_provider

logger = logging.getLogger(__name__)

flashcard_router = APIRouter(prefix="/api/topics", tags=["flashcards"])

VALID_REVIEW_QUALITIES = (1, 3, 4, 5)


class FlashcardGenerateRequest(BaseModel):
    force_regenerate: bool = Field(
        default=True,
        description="Whether to regenerate flashcards if they already exist",
    )


class FlashcardReviewRequest(BaseModel):
    quality: Literal[1, 3, 4, 5] = Field(
        description="SM-2 quality rating: Again=1, Hard=3, Good=4, Easy=5"
    )


def _resolve_user_llm_context(user_id: int, db: Session) -> tuple[Optional[str], Optional[str]]:
    try:
        provider_name = get_user_llm_provider(user_id, db)
        api_key = get_user_gemini_key(user_id, db)
        return provider_name, api_key
    except Exception:
        return None, None


@flashcard_router.post("/flashcards/{flashcard_id}/review")
def review_flashcard(
    flashcard_id: int,
    payload: FlashcardReviewRequest,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Record a spaced-repetition review rating and return the updated SM-2 schedule."""
    if payload.quality not in VALID_REVIEW_QUALITIES:
        raise HTTPException(
            status_code=400,
            detail="quality must be one of 1 (Again), 3 (Hard), 4 (Good), or 5 (Easy)",
        )
    try:
        return record_review(
            user_id=current_user_id,
            flashcard_id=flashcard_id,
            quality=payload.quality,
            db=db,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Error recording flashcard review for card %s: %s", flashcard_id, exc)
        raise HTTPException(status_code=500, detail=str(exc))


@flashcard_router.get("/{topic_id}/flashcards")
def get_topic_flashcards(
    topic_id: int,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Fetch flashcards for a topic merged with the user's SM-2 state and due_count."""
    try:
        return get_due_flashcards(current_user_id, topic_id, db)
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Error fetching flashcards for topic %s: %s", topic_id, exc)
        raise HTTPException(status_code=500, detail=str(exc))


@flashcard_router.post("/{topic_id}/flashcards/generate")
def generate_topic_flashcards(
    topic_id: int,
    payload: Optional[FlashcardGenerateRequest] = Body(default=None),
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Generate flashcards from the topic content and return the merged deck."""
    force_regenerate = payload.force_regenerate if payload is not None else True
    try:
        provider_name, api_key = _resolve_user_llm_context(current_user_id, db)
        get_or_generate_flashcards(
            topic_id=topic_id,
            db=db,
            force_regenerate=force_regenerate,
            api_key=api_key,
            provider_name=provider_name,
        )
        return get_due_flashcards(current_user_id, topic_id, db)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Error generating flashcards for topic %s: %s", topic_id, exc)
        raise HTTPException(status_code=500, detail=str(exc))
