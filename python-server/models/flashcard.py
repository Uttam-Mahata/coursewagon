"""SQLAlchemy models for topic flashcards and SM-2 spaced repetition reviews."""

from datetime import datetime
from typing import Any

from extensions import Base, db


class Flashcard(Base):
    __tablename__ = "flashcards"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    topic_id = db.Column(
        db.Integer,
        db.ForeignKey("topics.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    front = db.Column(db.Text, nullable=False)
    back = db.Column(db.Text, nullable=False)
    hint = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "topic_id": self.topic_id,
            "front": self.front,
            "back": self.back,
            "hint": self.hint,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class FlashcardReview(Base):
    __tablename__ = "flashcard_reviews"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    flashcard_id = db.Column(
        db.Integer,
        db.ForeignKey("flashcards.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    ease_factor = db.Column(db.Float, default=2.5, nullable=False)
    interval_days = db.Column(db.Integer, default=0, nullable=False)
    repetitions = db.Column(db.Integer, default=0, nullable=False)
    next_review_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    last_reviewed_at = db.Column(db.DateTime, nullable=True)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "flashcard_id": self.flashcard_id,
            "ease_factor": self.ease_factor,
            "interval_days": self.interval_days,
            "repetitions": self.repetitions,
            "next_review_at": self.next_review_at.isoformat() if self.next_review_at else None,
            "last_reviewed_at": self.last_reviewed_at.isoformat() if self.last_reviewed_at else None,
        }
