"""Service for topic flashcards generation and SM-2 spaced repetition scheduling."""

from datetime import datetime, timedelta
import json
import logging
import re
from typing import Any, Optional

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from models.content import Content
from models.flashcard import Flashcard, FlashcardReview
from models.topic import Topic
from utils.llm_provider import LLMProviderFactory

logger = logging.getLogger(__name__)

MIN_FLASHCARDS = 6
MAX_FLASHCARDS = 12
MIN_EASE_FACTOR = 1.3
DEFAULT_EASE_FACTOR = 2.5

FLASHCARD_GENERATION_INSTRUCTION = (
    "You are an expert educator creating concise spaced-repetition study flashcards from lesson content. "
    "Extract between 6 and 12 high-value flashcards covering key terms, formulas, definitions, and concepts. "
    "Each flashcard must have a clear prompt or term on 'front', a crisp accurate explanation on 'back', "
    "and an optional short 'hint'. "
    "Return ONLY valid JSON matching the requested schema."
)


class FlashcardSchema(BaseModel):
    front: str = Field(description="Question, key term, or concept prompt")
    back: str = Field(description="Concise definition, formula, or answer")
    hint: Optional[str] = Field(default=None, description="Optional short memory cue")


class FlashcardGenerationOutput(BaseModel):
    cards: list[FlashcardSchema] = Field(
        description="List of 6 to 12 flashcards extracted from the topic content"
    )


def compute_sm2(
    quality: int,
    repetitions: int,
    interval_days: int,
    ease_factor: float,
) -> dict[str, Any]:
    """
    Pure SM-2 spaced repetition scheduler.

    quality: integer in 0..5 (Again=1, Hard=3, Good=4, Easy=5)
    repetitions: prior successful consecutive review count
    interval_days: prior review interval in days
    ease_factor: prior ease factor (minimum 1.3, default 2.5)
    """
    if isinstance(quality, bool) or not isinstance(quality, int) or quality < 0 or quality > 5:
        raise ValueError("quality must be an integer between 0 and 5")

    reps = max(0, int(repetitions))
    prev_interval = max(0, int(interval_days))
    ef = max(MIN_EASE_FACTOR, float(ease_factor))

    # Update ease factor per SM-2 formula
    new_ef = ef + (0.1 - (5 - quality) * (0.08 + (5 - quality) * 0.02))
    new_ef = max(MIN_EASE_FACTOR, round(new_ef, 4))

    if quality < 3:
        # Lapse: reset repetitions and schedule for next day
        new_reps = 0
        new_interval = 1
    else:
        if reps == 0:
            new_interval = 1
        elif reps == 1:
            new_interval = 6
        else:
            new_interval = max(1, round(prev_interval * new_ef))
        new_reps = reps + 1

    return {
        "ease_factor": new_ef,
        "interval_days": new_interval,
        "repetitions": new_reps,
    }


def _strip_code_fences(raw_text: str) -> str:
    text = (raw_text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _parse_flashcards_json(raw_text: str) -> list[dict[str, Any]]:
    cleaned = _strip_code_fences(raw_text)
    if not cleaned:
        return []

    candidates = [cleaned]
    obj_match = re.search(r"\{[\s\S]*\}", cleaned)
    if obj_match:
        candidates.append(obj_match.group(0))
    arr_match = re.search(r"\[[\s\S]*\]", cleaned)
    if arr_match:
        candidates.append(arr_match.group(0))

    for candidate in candidates:
        try:
            parsed = json.loads(candidate)
        except (TypeError, ValueError):
            continue
        if isinstance(parsed, dict):
            for key in ("cards", "flashcards", "items"):
                if isinstance(parsed.get(key), list):
                    return [c for c in parsed[key] if isinstance(c, dict)]
        if isinstance(parsed, list):
            return [c for c in parsed if isinstance(c, dict)]
    return []


def _normalize_flashcards(raw_cards: list[dict[str, Any]]) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    seen_fronts: set[str] = set()

    for item in raw_cards:
        front = str(item.get("front") or item.get("term") or item.get("question") or "").strip()
        back = str(item.get("back") or item.get("definition") or item.get("answer") or "").strip()
        if not front or not back:
            continue
        key = front.lower()
        if key in seen_fronts:
            continue
        seen_fronts.add(key)

        hint_val = item.get("hint")
        hint = str(hint_val).strip() if hint_val is not None and str(hint_val).strip() else None

        normalized.append({"front": front, "back": back, "hint": hint})
        if len(normalized) >= MAX_FLASHCARDS:
            break

    return normalized


def _build_fallback_flashcards(topic_name: str, content_text: str) -> list[dict[str, Any]]:
    """Build deterministic flashcards from bold terms, headings, and sentences."""
    cards: list[dict[str, Any]] = []
    seen: set[str] = set()

    # Extract "**Term**: definition" or "**Term** - definition" patterns
    for term, definition in re.findall(
        r"\*\*([^*]{2,60})\*\*\s*[:\-–]\s*([^\n]{10,240})",
        content_text or "",
    ):
        front = term.strip()
        back = re.sub(r"[#*`]+", "", definition).strip()
        if front.lower() not in seen and back:
            seen.add(front.lower())
            cards.append({"front": front, "back": back, "hint": f"Key term in {topic_name}"})

    # Extract headings paired with following paragraph snippet
    sections = re.split(r"(^#{1,4}\s+.+$)", content_text or "", flags=re.MULTILINE)
    for i in range(1, len(sections) - 1, 2):
        heading = sections[i].strip().lstrip("#").strip()
        body = re.sub(r"[#*`>_\-]+", " ", sections[i + 1]).strip()
        body = re.sub(r"\s+", " ", body)
        if heading and body and heading.lower() not in seen:
            seen.add(heading.lower())
            cards.append(
                {
                    "front": f"What is '{heading}' in {topic_name}?",
                    "back": body[:240],
                    "hint": f"Section from {topic_name}",
                }
            )

    # Pad up to MIN_FLASHCARDS using sentences from content
    sentences = [
        s.strip()
        for s in re.split(r"(?<=[.!?])\s+", re.sub(r"[#*`>_\-]+", " ", content_text or ""))
        if len(s.strip()) >= 20
    ]
    idx = 1
    while len(cards) < MIN_FLASHCARDS:
        snippet = sentences[(idx - 1) % len(sentences)] if sentences else f"Key principle #{idx} of {topic_name}."
        front = f"{topic_name} — Key Takeaway #{idx}"
        if front.lower() not in seen:
            seen.add(front.lower())
            cards.append(
                {
                    "front": front,
                    "back": snippet[:240],
                    "hint": "Recall the core explanation from the lesson.",
                }
            )
        idx += 1

    return cards[:MAX_FLASHCARDS]


def get_or_generate_flashcards(
    topic_id: int,
    db: Session,
    force_regenerate: bool = False,
    api_key: Optional[str] = None,
    provider_name: Optional[str] = None,
) -> list[dict[str, Any]]:
    """Return existing flashcards for a topic or generate 6-12 cards from its Content."""
    existing = (
        db.query(Flashcard)
        .filter(Flashcard.topic_id == topic_id)
        .order_by(Flashcard.id.asc())
        .all()
    )
    if existing and not force_regenerate:
        return [card.to_dict() for card in existing]

    topic = db.query(Topic).filter(Topic.id == topic_id).first()
    if not topic:
        raise LookupError(f"Topic {topic_id} not found")

    content_record = db.query(Content).filter(Content.topic_id == topic_id).first()
    content_text = (content_record.content if content_record and content_record.content else "").strip()
    if not content_text:
        raise ValueError(f"Topic {topic_id} has no content available to generate flashcards")

    cards_data: list[dict[str, Any]] = []
    try:
        provider = LLMProviderFactory.get_provider(provider_name=provider_name, api_key=api_key)
        prompt = (
            f"Topic Title: {topic.name}\n\n"
            f"Lesson Content:\n{content_text[:12000]}\n\n"
            "Extract 6 to 12 flashcards (front, back, optional hint) covering the key concepts and terms."
        )
        raw_response = provider.generate_structured(
            prompt=prompt,
            instruction=FLASHCARD_GENERATION_INSTRUCTION,
            output_schema=FlashcardGenerationOutput,
        )
        cards_data = _normalize_flashcards(_parse_flashcards_json(raw_response))
    except Exception as exc:
        logger.warning("LLM flashcard generation failed for topic_id=%s; using fallback: %s", topic_id, exc)

    if len(cards_data) < MIN_FLASHCARDS:
        fallback = _build_fallback_flashcards(topic.name, content_text)
        seen_fronts = {c["front"].lower() for c in cards_data}
        for fb in fallback:
            if len(cards_data) >= MIN_FLASHCARDS:
                break
            if fb["front"].lower() not in seen_fronts:
                seen_fronts.add(fb["front"].lower())
                cards_data.append(fb)

    if existing and force_regenerate:
        for old_card in existing:
            db.delete(old_card)
        db.flush()

    now = datetime.utcnow()
    created_cards: list[Flashcard] = []
    for item in cards_data[:MAX_FLASHCARDS]:
        card = Flashcard(
            topic_id=topic_id,
            front=item["front"],
            back=item["back"],
            hint=item.get("hint"),
            created_at=now,
        )
        db.add(card)
        created_cards.append(card)

    db.commit()
    for card in created_cards:
        try:
            db.refresh(card)
        except Exception:
            pass

    return [card.to_dict() for card in created_cards]


def record_review(
    user_id: int,
    flashcard_id: int,
    quality: int,
    db: Session,
    now: Optional[datetime] = None,
) -> dict[str, Any]:
    """Record a spaced-repetition review for a user and flashcard using SM-2."""
    card = db.query(Flashcard).filter(Flashcard.id == flashcard_id).first()
    if not card:
        raise LookupError(f"Flashcard {flashcard_id} not found")

    review = (
        db.query(FlashcardReview)
        .filter(
            FlashcardReview.user_id == user_id,
            FlashcardReview.flashcard_id == flashcard_id,
        )
        .first()
    )

    prev_reps = review.repetitions if review else 0
    prev_interval = review.interval_days if review else 0
    prev_ef = review.ease_factor if review else DEFAULT_EASE_FACTOR

    sm2 = compute_sm2(
        quality=quality,
        repetitions=prev_reps,
        interval_days=prev_interval,
        ease_factor=prev_ef,
    )

    current_time = now or datetime.utcnow()
    next_review = current_time + timedelta(days=sm2["interval_days"])

    if review:
        review.ease_factor = sm2["ease_factor"]
        review.interval_days = sm2["interval_days"]
        review.repetitions = sm2["repetitions"]
        review.last_reviewed_at = current_time
        review.next_review_at = next_review
    else:
        review = FlashcardReview(
            user_id=user_id,
            flashcard_id=flashcard_id,
            ease_factor=sm2["ease_factor"],
            interval_days=sm2["interval_days"],
            repetitions=sm2["repetitions"],
            last_reviewed_at=current_time,
            next_review_at=next_review,
        )
        db.add(review)

    db.commit()
    try:
        db.refresh(review)
    except Exception:
        pass

    return {
        "flashcard_id": flashcard_id,
        "ease_factor": review.ease_factor,
        "interval_days": review.interval_days,
        "repetitions": review.repetitions,
        "next_review_at": review.next_review_at.isoformat(),
        "last_reviewed_at": review.last_reviewed_at.isoformat(),
    }


def get_due_flashcards(
    user_id: int,
    topic_id: int,
    db: Session,
    now: Optional[datetime] = None,
) -> dict[str, Any]:
    """Return all topic flashcards merged with the user's SM-2 state and due_count."""
    current_time = now or datetime.utcnow()
    cards = (
        db.query(Flashcard)
        .filter(Flashcard.topic_id == topic_id)
        .order_by(Flashcard.id.asc())
        .all()
    )
    if not cards:
        return {
            "topic_id": topic_id,
            "cards": [],
            "total_count": 0,
            "due_count": 0,
        }

    card_ids = [c.id for c in cards]
    reviews = (
        db.query(FlashcardReview)
        .filter(
            FlashcardReview.user_id == user_id,
            FlashcardReview.flashcard_id.in_(card_ids),
        )
        .all()
    )
    review_by_card = {r.flashcard_id: r for r in reviews}

    merged: list[dict[str, Any]] = []
    due_count = 0

    for card in cards:
        rev = review_by_card.get(card.id)
        if rev is None:
            is_due = True
            ease_factor = DEFAULT_EASE_FACTOR
            interval_days = 0
            repetitions = 0
            next_review_at = None
            last_reviewed_at = None
        else:
            is_due = rev.next_review_at is None or rev.next_review_at <= current_time
            ease_factor = rev.ease_factor
            interval_days = rev.interval_days
            repetitions = rev.repetitions
            next_review_at = rev.next_review_at.isoformat() if rev.next_review_at else None
            last_reviewed_at = rev.last_reviewed_at.isoformat() if rev.last_reviewed_at else None

        if is_due:
            due_count += 1

        merged.append(
            {
                "id": card.id,
                "topic_id": card.topic_id,
                "front": card.front,
                "back": card.back,
                "hint": card.hint,
                "ease_factor": ease_factor,
                "interval_days": interval_days,
                "repetitions": repetitions,
                "next_review_at": next_review_at,
                "last_reviewed_at": last_reviewed_at,
                "is_due": is_due,
            }
        )

    return {
        "topic_id": topic_id,
        "cards": merged,
        "total_count": len(merged),
        "due_count": due_count,
    }
