# services/subject_service.py
from repositories.subject_repo import SubjectRepository
from models.subject import Subject
from models.schemas import SubjectContent
from repositories.course_repo import CourseRepository
from utils.gemini_helper import GeminiHelper, extract_sql_query
from utils.unified_storage_helper import storage_helper
from utils.cache_helper import cache_helper, invalidate_cache
from sqlalchemy.orm import Session
import logging
import json
from agents.curriculum_agents import SUBJECT_INSTRUCTION, get_subject_agent
from agents.schemas import SubjectListOutput
from utils.llm_provider import LLMProviderFactory
from services.image_service import queue_subject_cover_image
from utils.generation_lock import generation_lock

logger = logging.getLogger(__name__)

class SubjectService:
    def __init__(self, db: Session):
        self.subject_repo = SubjectRepository(db)
        self.course_repo = CourseRepository(db)
        self.storage_helper = storage_helper

    def generate_subjects(self, course_id, api_key: str = None, force: bool = False):
        with generation_lock(f"subjects:{course_id}"):
            if hasattr(self.subject_repo, "db"):
                self.subject_repo.db.expire_all()
            if not force and self.subject_repo.get_subjects_by_course_id(course_id):
                logger.info(f"Subjects already exist for course_id={course_id}; skipping duplicate generation")
                return {"message": "Subjects already generated", "already_exists": True}

            course = self.course_repo.get_course_by_id(course_id)
            if not course:
                raise Exception("Course not found")

            provider = LLMProviderFactory.get_provider(api_key=api_key)
            prompt = f"""
            Course Name: {course.name}
            Course Description: {course.description}

            Generate subjects for this course.
            """

            try:
                response_text = provider.generate_structured(
                    prompt=prompt,
                    instruction=SUBJECT_INSTRUCTION,
                    output_schema=SubjectListOutput,
                    agent_factory=get_subject_agent,
                )

                response_data = json.loads(response_text)

                if course.has_subjects:
                    self.subject_repo.delete_subjects_by_course_id(course_id)

                created_subjects = []

                for subject_name in response_data['subjects']:
                    subject = Subject(
                        course_id=course_id,
                        name=subject_name
                    )
                    created_subject = self.subject_repo.add_subject(subject)
                    created_subjects.append(created_subject)

                    queue_subject_cover_image(
                        course_id=course_id,
                        subject_id=created_subject.id,
                        subject_name=subject_name,
                        course_name=course.name,
                        api_key=api_key,
                    )

                self.course_repo.set_has_subjects(course_id, True)

                invalidate_cache(f"subjects:course:{course_id}")
                invalidate_cache(f"course:{course_id}")

                return {"message": "Subjects generated successfully"}

            except Exception as e:
                raise Exception(f"Error generating subjects: {e}")

    def get_subjects_by_course_id(self, course_id):
        # Cache subjects for 5 minutes
        cache_key = f"subjects:course:{course_id}"
        cached = cache_helper.get(cache_key)
        if cached is not None:
            logger.debug(f"Returning cached subjects for course {course_id}")
            return cached
        
        subjects = self.subject_repo.get_subjects_by_course_id(course_id)
        result = [subject.to_dict() for subject in subjects]
        cache_helper.set(cache_key, result, ttl=300)
        return result

    def create_subject(self, course_id, name):
        logger.info(f"Creating new subject for course_id: {course_id}")
        
        # Verify course exists
        course = self.course_repo.get_course_by_id(course_id)
        if not course:
            logger.error(f"Course not found for id: {course_id}")
            raise Exception("Course not found")
            
        try:
            subject = self.subject_repo.create_subject(course_id, name)
            
            # If this is first subject, mark course as having subjects
            if not course.has_subjects:
                self.course_repo.set_has_subjects(course_id, True)
                
            queue_subject_cover_image(
                course_id=course_id,
                subject_id=subject.id,
                subject_name=name,
                course_name=course.name,
            )
            
            # Invalidate caches
            invalidate_cache(f"subjects:course:{course_id}")
                
            return subject.to_dict()
        except Exception as e:
            logger.error(f"Error creating subject: {str(e)}")
            raise Exception(f"Error creating subject: {str(e)}")

    def update_subject(self, subject_id, name):
        logger.info(f"Updating subject id: {subject_id}")
        
        try:
            subject = self.subject_repo.update_subject(subject_id, name)
            if subject:
                # Invalidate caches
                invalidate_cache(f"subjects:course:{subject.course_id}")
                invalidate_cache(f"subject:{subject_id}")
                return subject.to_dict()
            else:
                logger.error(f"Subject not found for id: {subject_id}")
                raise Exception("Subject not found")
        except Exception as e:
            logger.error(f"Error updating subject: {str(e)}")
            raise Exception(f"Error updating subject: {str(e)}")
            
    def delete_subject(self, subject_id):
        logger.info(f"Deleting subject id: {subject_id}")
        
        try:
            # Get subject before deleting to invalidate course cache
            subject = self.subject_repo.get_subject_by_id(subject_id)
            success = self.subject_repo.delete_subject(subject_id)
            if success:
                # Invalidate caches
                if subject:
                    invalidate_cache(f"subjects:course:{subject.course_id}")
                invalidate_cache(f"subject:{subject_id}")
                return {"message": "Subject deleted successfully"}
            else:
                logger.error(f"Subject not found for id: {subject_id}")
                raise Exception("Subject not found")
        except Exception as e:
            logger.error(f"Error deleting subject: {str(e)}")
            raise Exception(f"Error deleting subject: {str(e)}")