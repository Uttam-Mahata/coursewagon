"""Routes for exporting courses and chapters as downloadable Markdown or print-ready HTML."""

import logging
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy.orm import Session

from extensions import get_db
from middleware.auth_middleware import get_current_user_id
from repositories.course_repo import CourseRepository
from repositories.enrollment_repository import EnrollmentRepository
from services.export_service import ExportService
from utils.rate_limiter import get_public_rate_limit, limiter

logger = logging.getLogger(__name__)

export_router = APIRouter(prefix="/api/courses", tags=["export"])


def _require_course_access(db: Session, course_id: int, current_user_id: int) -> None:
    course = CourseRepository(db).get_course_by_id(course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found")
    if course.user_id != current_user_id:
        enrollment = (
            EnrollmentRepository(db).get_enrollment(current_user_id, course_id)
            if course.is_published
            else None
        )
        if enrollment is None or enrollment.status not in ("active", "completed"):
            raise HTTPException(status_code=403, detail="You do not have access to this course")


@export_router.get("/{course_id}/export")
@limiter.limit(get_public_rate_limit("get_content"))
def export_course(
    request: Request,
    response: Response,
    course_id: int,
    format: str = Query("markdown", description="Export format: markdown or html"),
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    _require_course_access(db, course_id, current_user_id)
    try:
        payload, media_type, filename = ExportService(db).export_course(course_id, fmt=format)
        return Response(
            content=payload,
            media_type=media_type,
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "Cache-Control": "private, no-store",
            },
        )
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except LookupError as le:
        raise HTTPException(status_code=404, detail=str(le))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error exporting course {course_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@export_router.get("/{course_id}/subjects/{subject_id}/chapters/{chapter_id}/export")
@limiter.limit(get_public_rate_limit("get_content"))
def export_chapter(
    request: Request,
    response: Response,
    course_id: int,
    subject_id: int,
    chapter_id: int,
    format: str = Query("markdown", description="Export format: markdown or html"),
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    _require_course_access(db, course_id, current_user_id)
    try:
        payload, media_type, filename = ExportService(db).export_chapter(
            course_id, subject_id, chapter_id, fmt=format
        )
        return Response(
            content=payload,
            media_type=media_type,
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "Cache-Control": "private, no-store",
            },
        )
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except LookupError as le:
        raise HTTPException(status_code=404, detail=str(le))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error exporting chapter {chapter_id} of course {course_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))
