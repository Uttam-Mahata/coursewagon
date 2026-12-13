"""Idempotent TiDB/MySQL-compatible migration to add content_mode to courses."""

import logging
from sqlalchemy import inspect, text
from extensions import db

logger = logging.getLogger(__name__)


def add_content_mode() -> bool:
    """Add content_mode VARCHAR(32) NOT NULL DEFAULT 'auto' to courses if missing."""
    try:
        engine = db.engine
        inspector = inspect(engine)
        existing_columns = {col["name"].lower() for col in inspector.get_columns("courses")}
        if "content_mode" in existing_columns:
            logger.info("courses.content_mode column already exists, skipping")
            return True

        with engine.connect() as connection:
            try:
                connection.execute(
                    text(
                        "ALTER TABLE courses "
                        "ADD COLUMN content_mode VARCHAR(32) NOT NULL DEFAULT 'auto'"
                    )
                )
                connection.commit()
                logger.info("Added content_mode column to courses table")
            except Exception as e:
                err_msg = str(e).lower()
                if "1060" in err_msg or "duplicate column" in err_msg or "already exists" in err_msg:
                    logger.info("courses.content_mode column already exists, skipping")
                else:
                    raise
        return True
    except Exception as e:
        logger.error(f"Error during add_content_mode migration: {e}")
        return False


run_migration = add_content_mode
