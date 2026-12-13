"""SQLAlchemy models for interactive topic quizzes and user quiz attempts."""

from datetime import datetime
import json
from typing import Any

from extensions import Base, db


class TopicQuiz(Base):
    __tablename__ = "topic_quizzes"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    topic_id = db.Column(
        db.Integer,
        db.ForeignKey("topics.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    questions_json = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )

    def get_questions(self) -> list[dict[str, Any]]:
        """Safely deserialize stored quiz questions."""
        if not self.questions_json:
            return []
        try:
            parsed = json.loads(self.questions_json)
            return parsed if isinstance(parsed, list) else []
        except (TypeError, ValueError):
            return []

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "topic_id": self.topic_id,
            "questions": self.get_questions(),
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class QuizAttempt(Base):
    __tablename__ = "quiz_attempts"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    topic_id = db.Column(
        db.Integer,
        db.ForeignKey("topics.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    score = db.Column(db.Float, nullable=False)
    correct_count = db.Column(db.Integer, nullable=False)
    total_count = db.Column(db.Integer, nullable=False)
    answers_json = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    def get_answers(self) -> list[dict[str, Any]]:
        """Safely deserialize graded answer records."""
        if not self.answers_json:
            return []
        try:
            parsed = json.loads(self.answers_json)
            return parsed if isinstance(parsed, list) else []
        except (TypeError, ValueError):
            return []

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "topic_id": self.topic_id,
            "score": self.score,
            "correct_count": self.correct_count,
            "total_count": self.total_count,
            "passed": bool(self.score is not None and self.score >= 70.0),
            "results": self.get_answers(),
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
