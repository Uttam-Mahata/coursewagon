from utils.llm_provider import LLMProviderFactory, get_current_llm_provider
from utils.unified_storage_helper import storage_helper
from repositories.course_repo import CourseRepository
from repositories.subject_repo import SubjectRepository
from sqlalchemy.orm import Session
import logging

logger = logging.getLogger(__name__)

class ImageService:
    def __init__(self, db: Session, user_api_key: str = None):
        self.course_repo = CourseRepository(db)
        self.subject_repo = SubjectRepository(db)
        self.storage_helper = storage_helper
        self.user_api_key = user_api_key
        
    def generate_course_image(self, course_id):
        """Generate and store a cover image for a course"""
        try:
            # Get course details
            course = self.course_repo.get_course_by_id(course_id)
            if not course:
                raise ValueError(f"Course not found: {course_id}")
                
            generator = LLMProviderFactory.get_image_generator(api_key=self.user_api_key)
            logger.info(f"Generating image for course '{course.name}' (ID: {course_id})")
            image_bytes = generator.generate_course_image(course.name, course.description)
            if not image_bytes:
                raise ValueError("Failed to generate image")
            
            logger.info(f"Image generated successfully, size: {len(image_bytes)} bytes")
            
            # Save a local copy for debugging
            local_debug_path = f"/tmp/course_{course_id}_image_debug.png"
            try:
                with open(local_debug_path, 'wb') as f:
                    f.write(image_bytes)
                logger.info(f"Debug image saved to {local_debug_path}")
            except Exception as save_err:
                logger.warning(f"Could not save debug image: {str(save_err)}")
            
            # Upload the image to storage (GCS primary, Azure/Firebase fallback)
            image_path = f"courses/{course_id}/cover"
            logger.info(f"Uploading image to storage path: {image_path}")
            image_url = self.storage_helper.upload_image(image_bytes, image_path)
            logger.info(f"Image uploaded successfully using {self.storage_helper.get_primary_provider_name()}, URL: {image_url}")
            
            # Delete old image if it exists
            old_image_url = self.course_repo.get_course_image_url(course_id)
            if old_image_url:
                logger.info(f"Deleting old image: {old_image_url}")
                self.storage_helper.delete_image(old_image_url)
            
            # Update the course with the new image URL
            logger.info(f"Updating course with new image URL: {image_url}")
            updated_course = self.course_repo.update_course_image(course_id, image_url)
            
            return updated_course.to_dict() if updated_course else None
            
        except Exception as e:
            logger.error(f"Error generating course image: {str(e)}")
            raise
            
    def generate_subject_image(self, course_id, subject_id):
        """Generate and store a cover image for a subject"""
        try:
            # Get subject details
            subject = self.subject_repo.get_subject_by_id(subject_id)
            if not subject:
                raise ValueError(f"Subject not found: {subject_id}")
                
            # Get course name for context
            course = self.course_repo.get_course_by_id(course_id)
            if not course:
                raise ValueError(f"Course not found: {course_id}")
                
            generator = LLMProviderFactory.get_image_generator(api_key=self.user_api_key)
            image_bytes = generator.generate_subject_image(subject.name, course.name)
            if not image_bytes:
                raise ValueError("Failed to generate image")
                
                # Upload the image to storage (GCS primary, Azure/Firebase fallback)
                image_path = f"courses/{course_id}/subjects/{subject_id}/cover"
                image_url = self.storage_helper.upload_image(image_bytes, image_path)
                
                # Delete old image if it exists
                old_image_url = self.subject_repo.get_subject_image_url(subject_id)
                if old_image_url:
                    self.storage_helper.delete_image(old_image_url)            # Update the subject with the new image URL
            updated_subject = self.subject_repo.update_subject_image(subject_id, image_url)
            
            return updated_subject.to_dict() if updated_subject else None
            
        except Exception as e:
            logger.error(f"Error generating subject image: {str(e)}")
            raise
            
    def generate_images_for_subjects(self, course_id):
        """Generate images for all subjects in a course"""
        try:
            # Get all subjects for the course
            subjects = self.subject_repo.get_subjects_by_course_id(course_id)
            
            results = []
            for subject in subjects:
                try:
                    result = self.generate_subject_image(course_id, subject.id)
                    results.append(result)
                except Exception as e:
                    logger.error(f"Error generating image for subject {subject.id}: {str(e)}")
                    results.append({"id": subject.id, "error": str(e)})
                    
            return results
            
        except Exception as e:
            logger.error(f"Error generating images for subjects: {str(e)}")
            raise

    def check_image_url(self, image_url):
        """Check if an image URL is valid and accessible"""
        try:
            import requests
            from PIL import Image
            from io import BytesIO
            
            # Try to fetch the image
            response = requests.get(image_url, timeout=5)
            response.raise_for_status()
            
            # Try to open it as an image
            Image.open(BytesIO(response.content))
            
            # If we got here, it's a valid image
            return {"valid": True, "message": "Image is valid"}
        except Exception as e:
            logger.error(f"Image URL check failed: {str(e)}")
            return {"valid": False, "error": str(e)}


def _run_background_cover_image(
    generate_fn,
    storage_path: str,
    save_url_fn,
    cache_keys: list[str],
    label: str,
) -> None:
    """Generate, upload, and persist a cover image using an isolated DB session."""
    from extensions import SessionLocal
    from utils.cache_helper import invalidate_cache

    db = SessionLocal()
    try:
        image_bytes = generate_fn()
        if not image_bytes:
            logger.warning(f"Background image generation returned no bytes for {label}")
            return

        image_url = storage_helper.upload_image(image_bytes, storage_path)
        save_url_fn(db, image_url)
        db.commit()

        for key in cache_keys:
            invalidate_cache(key)
        logger.info(f"Background cover image saved for {label}: {image_url}")
    except Exception as e:
        db.rollback()
        logger.error(f"Error in background image generation for {label}: {str(e)}")
    finally:
        db.close()


def queue_course_cover_image(
    course_id: int,
    course_name: str,
    course_description: str = "",
    user_id: int = None,
    api_key: str = None,
) -> None:
    """Queue course cover image generation and OCI upload in the background."""
    from services.background_task_service import background_task_service

    cache_keys = ["courses:all", f"course:{course_id}"]
    if user_id is not None:
        cache_keys.append(f"courses:user:{user_id}")

    resolved_provider = get_current_llm_provider()

    def _task():
        generator = LLMProviderFactory.get_image_generator(provider_name=resolved_provider, api_key=api_key)
        _run_background_cover_image(
            generate_fn=lambda: generator.generate_course_image(course_name, course_description),
            storage_path=f"courses/{course_id}/cover",
            save_url_fn=lambda db, url: CourseRepository(db).update_course_image(course_id, url),
            cache_keys=cache_keys,
            label=f"course:{course_id}",
        )

    background_task_service.run_in_background(_task)


def queue_subject_cover_image(
    course_id: int,
    subject_id: int,
    subject_name: str,
    course_name: str = "",
    api_key: str = None,
) -> None:
    """Queue subject cover image generation and OCI upload in the background."""
    from services.background_task_service import background_task_service

    resolved_provider = get_current_llm_provider()

    def _task():
        generator = LLMProviderFactory.get_image_generator(provider_name=resolved_provider, api_key=api_key)
        _run_background_cover_image(
            generate_fn=lambda: generator.generate_subject_image(subject_name, course_name),
            storage_path=f"courses/{course_id}/subjects/{subject_id}/cover",
            save_url_fn=lambda db, url: SubjectRepository(db).update_subject_image(subject_id, url),
            cache_keys=[f"subjects:course:{course_id}", f"course:{course_id}"],
            label=f"subject:{subject_id}",
        )

    background_task_service.run_in_background(_task)
