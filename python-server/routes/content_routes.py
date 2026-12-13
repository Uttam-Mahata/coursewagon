from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Request, Response
from pydantic import BaseModel
from middleware.auth_middleware import get_current_user_id
from services.content_service import (
    ContentService,
    GENERATION_STAGE_LABELS,
    get_generation_stage,
)
from repositories.enrollment_repository import EnrollmentRepository
from repositories.topic_repo import TopicRepository
from extensions import get_db
from sqlalchemy.orm import Session
from utils.rate_limiter import limiter, get_content_rate_limit, get_public_rate_limit
from utils.byok_helper import get_required_api_key
import logging

logger = logging.getLogger(__name__)

# Create FastAPI router instead of Flask Blueprint
content_router = APIRouter(prefix="/courses", tags=["content"])

# Use dependency injection for database session
def get_content_service(db: Session = Depends(get_db)):
    return ContentService(db)

def require_topic_owner(
    course_id: int,
    subject_id: int,
    chapter_id: int,
    topic_id: int,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> None:
    course = TopicRepository(db).get_course_for_topic_path(
        course_id, subject_id, chapter_id, topic_id
    )
    if course is None or course.user_id != current_user_id:
        raise HTTPException(status_code=403, detail="You do not have access to this topic")


# Pydantic models for request/response
class ContentCreate(BaseModel):
    content: str

class ContentUpdate(BaseModel):
    content: str

@content_router.post(
    '/{course_id}/subjects/{subject_id}/chapters/{chapter_id}/topics/{topic_id}/generate_content',
    dependencies=[Depends(require_topic_owner)],
)
@limiter.limit(get_content_rate_limit("update_content"))
def generate_content(
    request: Request,
    response: Response,
    course_id: int,
    subject_id: int,
    chapter_id: int,
    topic_id: int,
    api_key: str = Depends(get_required_api_key),
    content_service: ContentService = Depends(get_content_service),
):
    try:
        result = content_service.queue_generate_content(
            course_id, subject_id, chapter_id, topic_id, api_key=api_key
        )
        if result.get("status") == "generating":
            response.status_code = 202
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error generating content for topic {topic_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@content_router.get(
    '/{course_id}/subjects/{subject_id}/chapters/{chapter_id}/topics/{topic_id}/content'
)
@limiter.limit(get_public_rate_limit("get_content"))
def get_content(
    request: Request,
    response: Response,
    course_id: int,
    subject_id: int,
    chapter_id: int,
    topic_id: int,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
    content_service: ContentService = Depends(get_content_service),
):
    course = TopicRepository(db).get_course_for_topic_path(
        course_id, subject_id, chapter_id, topic_id
    )
    if course is None:
        raise HTTPException(status_code=404, detail="Topic not found")
    if course.user_id != current_user_id:
        enrollment = (
            EnrollmentRepository(db).get_enrollment(current_user_id, course_id)
            if course.is_published else None
        )
        if enrollment is None or enrollment.status not in ("active", "completed"):
            raise HTTPException(status_code=403, detail="You do not have access to this course")

    response.headers["Cache-Control"] = "private, no-store"
    content = content_service.get_content_by_topic_id(topic_id)
    gen_status = get_generation_stage(topic_id)
    if content is None:
        return {
            "content": None,
            "video_url": None,
            "generation_status": gen_status,
        }
    if gen_status and gen_status.get("stage") == "resolving_diagrams":
        return {**content, "generation_status": gen_status}
    return content


@content_router.get(
    '/{course_id}/subjects/{subject_id}/chapters/{chapter_id}/topics/{topic_id}/generation_status'
)
@limiter.limit(get_public_rate_limit("get_content"))
def get_generation_status(
    request: Request,
    response: Response,
    course_id: int,
    subject_id: int,
    chapter_id: int,
    topic_id: int,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
    content_service: ContentService = Depends(get_content_service),
):
    course = TopicRepository(db).get_course_for_topic_path(
        course_id, subject_id, chapter_id, topic_id
    )
    if course is None:
        raise HTTPException(status_code=404, detail="Topic not found")
    if course.user_id != current_user_id:
        enrollment = (
            EnrollmentRepository(db).get_enrollment(current_user_id, course_id)
            if course.is_published else None
        )
        if enrollment is None or enrollment.status not in ("active", "completed"):
            raise HTTPException(status_code=403, detail="You do not have access to this course")

    response.headers["Cache-Control"] = "private, no-store"
    status = get_generation_stage(topic_id)
    if status is not None:
        return status

    existing = content_service.content_repo.get_content_by_topic_id(topic_id)
    if existing:
        if existing.content and "diagram://" in existing.content:
            return {
                "topic_id": topic_id,
                "stage": "resolving_diagrams",
                "label": GENERATION_STAGE_LABELS["resolving_diagrams"],
                "updated_at": None,
            }
        return {
            "topic_id": topic_id,
            "stage": "completed",
            "label": GENERATION_STAGE_LABELS["completed"],
            "updated_at": None,
        }

    return {
        "topic_id": topic_id,
        "stage": "idle",
        "label": "Not started",
        "updated_at": None,
    }


@content_router.post(
    '/{course_id}/subjects/{subject_id}/chapters/{chapter_id}/topics/{topic_id}/content',
    dependencies=[Depends(require_topic_owner)],
)
@limiter.limit(get_content_rate_limit("update_content"))
def create_content_manual(
    request: Request,
    response: Response,
    course_id: int,
    subject_id: int,
    chapter_id: int,
    topic_id: int,
    content_data: ContentCreate,
    content_service: ContentService = Depends(get_content_service),
):
    try:
        if not content_data.content:
            raise HTTPException(status_code=400, detail="Content is required")

        result = content_service.create_content_manual(topic_id, content_data.content)
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating content for topic {topic_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@content_router.put(
    '/{course_id}/subjects/{subject_id}/chapters/{chapter_id}/topics/{topic_id}/content',
    dependencies=[Depends(require_topic_owner)],
)
@limiter.limit(get_content_rate_limit("update_content"))
def update_content(
    request: Request,
    response: Response,
    course_id: int,
    subject_id: int,
    chapter_id: int,
    topic_id: int,
    content_data: ContentUpdate,
    content_service: ContentService = Depends(get_content_service),
):
    try:
        if not content_data.content:
            raise HTTPException(status_code=400, detail="Content is required")

        result = content_service.update_content(topic_id, content_data.content)
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating content for topic {topic_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@content_router.delete(
    '/{course_id}/subjects/{subject_id}/chapters/{chapter_id}/topics/{topic_id}/content',
    dependencies=[Depends(require_topic_owner)],
)
@limiter.limit(get_content_rate_limit("delete_content"))
def delete_content(
    request: Request,
    response: Response,
    course_id: int,
    subject_id: int,
    chapter_id: int,
    topic_id: int,
    content_service: ContentService = Depends(get_content_service),
):
    try:
        result = content_service.delete_content(topic_id)
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting content for topic {topic_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

# Video upload endpoints
@content_router.post(
    '/{course_id}/subjects/{subject_id}/chapters/{chapter_id}/topics/{topic_id}/video',
    dependencies=[Depends(require_topic_owner)],
)
@limiter.limit(get_content_rate_limit("update_content"))
async def upload_video(
    request: Request,
    response: Response,
    course_id: int,
    subject_id: int,
    chapter_id: int,
    topic_id: int,
    video: UploadFile = File(...),
    content_service: ContentService = Depends(get_content_service),
):
    try:
        # Read video file
        video_bytes = await video.read()

        # Upload video
        result = content_service.upload_video(topic_id, video_bytes, video.filename)
        return result

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error uploading video: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@content_router.delete(
    '/{course_id}/subjects/{subject_id}/chapters/{chapter_id}/topics/{topic_id}/video',
    dependencies=[Depends(require_topic_owner)],
)
@limiter.limit(get_content_rate_limit("delete_content"))
def delete_video(
    request: Request,
    response: Response,
    course_id: int,
    subject_id: int,
    chapter_id: int,
    topic_id: int,
    content_service: ContentService = Depends(get_content_service),
):
    try:
        result = content_service.delete_video(topic_id)
        return result

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting video: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))
