"""FastAPI routes for interactive topic quizzes and instant feedback."""

import logging
from typing import Optional

from fastapi import APIRouter, Body, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from extensions import get_db
from middleware.auth_middleware import get_current_user_id
from services.quiz_service import (
    get_or_generate_quiz,
    get_quiz_for_user,
    submit_quiz_attempt,
)
from utils.byok_helper import get_user_gemini_key, get_user_llm_provider

logger = logging.getLogger(__name__)

quiz_router = APIRouter(prefix="/api/topics", tags=["quizzes"])


class QuizGenerateRequest(BaseModel):
    force_regenerate: bool = Field(
        default=True,
        description="Whether to regenerate the quiz if one already exists",
    )


class QuizAnswerItem(BaseModel):
    question_id: str
    answer: str = ""


class QuizSubmitRequest(BaseModel):
    answers: list[QuizAnswerItem] = Field(default_factory=list)


def _resolve_user_llm_context(user_id: int, db: Session) -> tuple[Optional[str], Optional[str]]:
    try:
        provider_name = get_user_llm_provider(user_id, db)
        api_key = get_user_gemini_key(user_id, db)
        return provider_name, api_key
    except Exception:
        return None, None


@quiz_router.get("/{topic_id}/quiz")
def get_topic_quiz(
    topic_id: int,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Fetch existing quiz questions and the authenticated user's latest attempt."""
    try:
        return get_quiz_for_user(current_user_id, topic_id, db)
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Error fetching quiz for topic %s: %s", topic_id, exc)
        raise HTTPException(status_code=500, detail=str(exc))


@quiz_router.post("/{topic_id}/quiz/generate")
def generate_topic_quiz(
    topic_id: int,
    payload: Optional[QuizGenerateRequest] = Body(default=None),
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Generate (or regenerate) a practice quiz from the topic's content."""
    force_regenerate = payload.force_regenerate if payload is not None else True
    try:
        provider_name, api_key = _resolve_user_llm_context(current_user_id, db)
        quiz_data = get_or_generate_quiz(
            topic_id=topic_id,
            db=db,
            force_regenerate=force_regenerate,
            api_key=api_key,
            provider_name=provider_name,
        )
        user_state = get_quiz_for_user(current_user_id, topic_id, db)
        return {
            "topic_id": topic_id,
            "questions": quiz_data.get("questions", []),
            "latest_attempt": user_state.get("latest_attempt"),
        }
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Error generating quiz for topic %s: %s", topic_id, exc)
        raise HTTPException(status_code=500, detail=str(exc))


@quiz_router.post("/{topic_id}/quiz/submit")
def submit_topic_quiz(
    topic_id: int,
    payload: QuizSubmitRequest,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Grade quiz answers, record attempt, and update topic mastery progress."""
    try:
        raw_answers = [
            {"question_id": item.question_id, "answer": item.answer}
            for item in payload.answers
        ]
        return submit_quiz_attempt(
            user_id=current_user_id,
            topic_id=topic_id,
            answers=raw_answers,
            db=db,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Error submitting quiz for topic %s: %s", topic_id, exc)
        raise HTTPException(status_code=500, detail=str(exc))
