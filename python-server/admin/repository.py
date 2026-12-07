from models.user import User
from models.course import Course
from models.subject import Subject
from models.chapter import Chapter
from models.topic import Topic
from models.content import Content
from models.testimonial import Testimonial
from admin.models import AdminStats
from utils.cache_helper import cache_helper
from sqlalchemy import func
from sqlalchemy.orm import Session
import logging

logger = logging.getLogger(__name__)

class AdminRepository:
    """Repository for admin-related database operations"""

    def __init__(self, db: Session):
        self.db = db

    def get_user_stats(self):
        """Get user statistics"""
        try:
            total_users = self.db.query(User).count()
            active_users = self.db.query(User).filter_by(is_active=True).count()
            recent_users = self.db.query(User).order_by(User.created_at.desc()).limit(10).all()
            recent_users_list = [user.to_dict() for user in recent_users]

            return {
                'total_users': total_users,
                'active_users': active_users,
                'recent_users': recent_users_list
            }
        except Exception as e:
            logger.error(f"Error getting user stats: {str(e)}")
            raise

    def get_course_stats(self):
        """Get course statistics"""
        try:
            total_courses = self.db.query(Course).count()
            recent_courses = self.db.query(Course).order_by(Course.created_at.desc()).limit(10).all()
            recent_courses_list = [course.to_dict() for course in recent_courses]

            return {
                'total_courses': total_courses,
                'recent_courses': recent_courses_list
            }
        except Exception as e:
            logger.error(f"Error getting course stats: {str(e)}")
            raise

    def get_content_stats(self):
        """Get detailed content statistics across all hierarchy levels"""
        try:
            total_subjects = self.db.query(Subject).count()
            total_chapters = self.db.query(Chapter).count()
            total_topics = self.db.query(Topic).count()
            total_content = self.db.query(Content).count()

            return {
                'total_subjects': total_subjects,
                'total_chapters': total_chapters,
                'total_topics': total_topics,
                'total_content': total_content
            }
        except Exception as e:
            logger.error(f"Error getting content stats: {str(e)}")
            raise

    def get_course_breakdown(self):
        """Get detailed breakdown of each course with content counts"""
        try:
            cache_key = "admin:course_breakdown"
            cached = cache_helper.get(cache_key)
            if cached is not None:
                logger.debug(f"Cache hit [{cache_key}]")
                return cached

            query = self.db.query(
                Course.id,
                Course.name,
                Course.description,
                Course.created_at,
                Course.image_url,
                Course.is_published,
                Course.published_at,
                Course.category,
                Course.difficulty_level,
                Course.estimated_duration_hours,
                Course.enrollment_count,
                func.count(func.distinct(Subject.id)).label('subjects_count'),
                func.count(func.distinct(Chapter.id)).label('chapters_count'),
                func.count(func.distinct(Topic.id)).label('topics_count'),
                func.count(func.distinct(Content.id)).label('content_count')
            )\
            .outerjoin(Subject, Course.id == Subject.course_id)\
            .outerjoin(Chapter, Subject.id == Chapter.subject_id)\
            .outerjoin(Topic, Chapter.id == Topic.chapter_id)\
            .outerjoin(Content, Topic.id == Content.topic_id)\
            .group_by(
                Course.id, Course.name, Course.description, Course.created_at,
                Course.image_url, Course.is_published, Course.published_at,
                Course.category, Course.difficulty_level,
                Course.estimated_duration_hours, Course.enrollment_count
            )\
            .order_by(Course.created_at.desc())

            results = query.all()

            breakdown = []
            for row in results:
                breakdown.append({
                    'course_id': row.id,
                    'course_name': row.name,
                    'course_description': row.description,
                    'created_at': row.created_at.isoformat() if row.created_at else None,
                    'subjects_count': row.subjects_count,
                    'chapters_count': row.chapters_count,
                    'topics_count': row.topics_count,
                    'content_count': row.content_count,
                    'image_url': row.image_url,
                    'is_published': row.is_published,
                    'published_at': row.published_at.isoformat() if row.published_at else None,
                    'category': row.category,
                    'difficulty_level': row.difficulty_level,
                    'estimated_duration_hours': row.estimated_duration_hours,
                    'enrollment_count': row.enrollment_count
                })

            cache_helper.set(cache_key, breakdown, ttl=120)
            return breakdown
        except Exception as e:
            logger.error(f"Error getting course breakdown: {str(e)}")
            raise

    def get_user_course_breakdown(self, user_id: int):
        """Get detailed breakdown of courses for a specific user"""
        try:
            cache_key = f"admin:user_breakdown:{user_id}"
            cached = cache_helper.get(cache_key)
            if cached is not None:
                logger.debug(f"Cache hit [{cache_key}]")
                return cached

            query = self.db.query(
                Course.id,
                Course.name,
                Course.description,
                Course.created_at,
                Course.image_url,
                Course.is_published,
                Course.published_at,
                Course.category,
                Course.difficulty_level,
                Course.estimated_duration_hours,
                Course.enrollment_count,
                func.count(func.distinct(Subject.id)).label('subjects_count'),
                func.count(func.distinct(Chapter.id)).label('chapters_count'),
                func.count(func.distinct(Topic.id)).label('topics_count'),
                func.count(func.distinct(Content.id)).label('content_count')
            )\
            .filter(Course.user_id == user_id)\
            .outerjoin(Subject, Course.id == Subject.course_id)\
            .outerjoin(Chapter, Subject.id == Chapter.subject_id)\
            .outerjoin(Topic, Chapter.id == Topic.chapter_id)\
            .outerjoin(Content, Topic.id == Content.topic_id)\
            .group_by(
                Course.id, Course.name, Course.description, Course.created_at,
                Course.image_url, Course.is_published, Course.published_at,
                Course.category, Course.difficulty_level,
                Course.estimated_duration_hours, Course.enrollment_count
            )\
            .order_by(Course.created_at.desc())

            results = query.all()

            breakdown = []
            for row in results:
                breakdown.append({
                    'course_id': row.id,
                    'course_name': row.name,
                    'course_description': row.description,
                    'created_at': row.created_at.isoformat() if row.created_at else None,
                    'subjects_count': row.subjects_count,
                    'chapters_count': row.chapters_count,
                    'topics_count': row.topics_count,
                    'content_count': row.content_count,
                    'image_url': row.image_url,
                    'is_published': row.is_published,
                    'published_at': row.published_at.isoformat() if row.published_at else None,
                    'category': row.category,
                    'difficulty_level': row.difficulty_level,
                    'estimated_duration_hours': row.estimated_duration_hours,
                    'enrollment_count': row.enrollment_count
                })

            cache_helper.set(cache_key, breakdown, ttl=120)
            return breakdown
        except Exception as e:
            logger.error(f"Error getting user course breakdown: {str(e)}")
            raise

    def get_testimonial_stats(self):
        """Get testimonial statistics"""
        try:
            total_testimonials = self.db.query(Testimonial).count()
            pending_testimonials = self.db.query(Testimonial).filter_by(is_approved=False).count()

            return {
                'total_testimonials': total_testimonials,
                'pending_testimonials': pending_testimonials
            }
        except Exception as e:
            logger.error(f"Error getting testimonial stats: {str(e)}")
            raise

    def get_pending_testimonials(self):
        """Get all pending testimonials"""
        try:
            testimonials = self.db.query(Testimonial).filter_by(is_approved=False).all()
            return [testimonial.to_dict() for testimonial in testimonials]
        except Exception as e:
            logger.error(f"Error getting pending testimonials: {str(e)}")
            raise

    def toggle_user_status(self, user_id, is_active):
        """Enable or disable a user account"""
        try:
            user = self.db.query(User).filter_by(id=user_id).first()
            if not user:
                return None

            user.is_active = is_active
            self.db.commit()
            return user.to_dict()
        except Exception as e:
            logger.error(f"Error toggling user status: {str(e)}")
            self.db.rollback()
            raise

    def toggle_admin_status(self, user_id, is_admin):
        """Grant or revoke admin privileges"""
        try:
            user = self.db.query(User).filter_by(id=user_id).first()
            if not user:
                return None

            user.is_admin = is_admin
            self.db.commit()
            return user.to_dict()
        except Exception as e:
            logger.error(f"Error toggling admin status: {str(e)}")
            self.db.rollback()
            raise

    def update_user_llm_provider(self, user_id, llm_provider):
        """Set a user's allowed LLM provider ('gemini' or 'agy')"""
        try:
            user = self.db.query(User).filter_by(id=user_id).first()
            if not user:
                return None

            user.llm_provider = llm_provider
            self.db.commit()
            return user.to_dict()
        except Exception as e:
            logger.error(f"Error updating user LLM provider: {str(e)}")
            self.db.rollback()
            raise
