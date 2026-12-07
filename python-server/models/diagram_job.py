"""Durable job queue model for deferred topic diagram generation/retries."""

from datetime import datetime
from extensions import db, Base


class DiagramJob(Base):
    __tablename__ = "diagram_jobs"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    course_id = db.Column(db.Integer, nullable=False, index=True)
    topic_id = db.Column(db.Integer, db.ForeignKey("topics.id", ondelete="CASCADE"), nullable=False, index=True)
    placeholder_index = db.Column(db.Integer, nullable=False, default=1)
    alt_text = db.Column(db.String(500), nullable=False)
    raw_query = db.Column(db.String(500), nullable=False)
    img_prompt = db.Column(db.Text, nullable=False)
    provider_name = db.Column(db.String(50), nullable=False, default="agy")
    status = db.Column(db.String(20), nullable=False, default="pending", index=True)
    attempts = db.Column(db.Integer, nullable=False, default=0)
    max_attempts = db.Column(db.Integer, nullable=False, default=10)
    next_retry_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, index=True)
    last_error = db.Column(db.Text, nullable=True)
    result_url = db.Column(db.String(500), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
