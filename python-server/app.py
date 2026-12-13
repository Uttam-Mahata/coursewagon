import os
import logging
from datetime import timedelta
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError, OperationalError
from dotenv import load_dotenv
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

# Load environment variables from .env file
load_dotenv()

# Set up logging
logging.basicConfig(
    level=logging.DEBUG if os.environ.get('DEBUG', 'False') == 'True' else logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Application version for health checks
APP_VERSION = "1.0.3"

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info("FastAPI application starting up")
    
    # Create all tables from models (safe on existing DBs — skips existing tables)
    try:
        from extensions import db
        db.create_all()
        logger.info("Database tables verified/created")
    except Exception as e:
        logger.error(f"Table creation failed: {str(e)}")

    # Run pending migrations (already-applied ones are skipped via schema_migrations table)
    try:
        from extensions import db
        from migrations import migration_tracker as mt
        from migrations.add_welcome_email_sent_column import add_welcome_email_sent_column
        from migrations.add_email_verification import run_migration as run_email_verification_migration
        from migrations.add_learner_functionality import run_all_migrations
        from migrations.add_video_url_to_content import add_video_url_to_content
        from migrations.add_database_indexes import add_database_indexes
        from migrations.add_course_reviews import run_migration as run_course_reviews_migration
        from migrations.add_enrollment_composite_index import add_enrollment_composite_index
        from migrations.add_gemini_api_key import add_gemini_api_key_column
        from migrations.add_content_mode import add_content_mode

        # Single DB round-trip to load applied migrations
        with db.engine.connect() as conn:
            mt.load(conn)

        mt.run("add_welcome_email_sent_column",  add_welcome_email_sent_column)
        mt.run("add_email_verification",          run_email_verification_migration)
        mt.run("add_learner_functionality",       run_all_migrations)
        mt.run("add_video_url_to_content",        add_video_url_to_content)
        mt.run("add_database_indexes",            add_database_indexes)
        mt.run("add_enrollment_composite_index",  add_enrollment_composite_index)
        mt.run("add_course_reviews",              run_course_reviews_migration)
        mt.run("add_gemini_api_key",              add_gemini_api_key_column)
        mt.run("add_content_mode",                add_content_mode)
        logger.info("Migrations complete")
    except Exception as e:
        logger.error(f"Migration runner failed: {str(e)}")
        # Non-fatal — server continues
    
    # Initialize background task service & deferred diagram retry scheduler
    diagram_scheduler = None
    try:
        from services.background_task_service import background_task_service
        logger.info("Background task service initialized")
        if not os.environ.get("PYTEST_CURRENT_TEST"):
            from apscheduler.schedulers.background import BackgroundScheduler
            from utils.diagram_helper import process_pending_diagram_jobs

            diagram_scheduler = BackgroundScheduler()
            diagram_scheduler.add_job(
                process_pending_diagram_jobs,
                "interval",
                minutes=5,
                id="process_pending_diagram_jobs",
                max_instances=1,
                coalesce=True,
            )
            diagram_scheduler.start()
            logger.info("Deferred diagram retry scheduler started (every 5 minutes)")
    except Exception as e:
        logger.error(f"Failed to initialize background task service: {str(e)}")
    
    yield
    
    # Shutdown
    logger.info("FastAPI application shutting down")
    
    # Cleanup scheduler & background task service
    try:
        if diagram_scheduler is not None:
            diagram_scheduler.shutdown(wait=False)
        from services.background_task_service import background_task_service
        background_task_service.shutdown()
        logger.info("Background task service shutdown completed")
    except Exception as e:
        logger.error(f"Error shutting down background task service: {str(e)}")

# Import database and routers
from extensions import db
from routes.course_routes import course_router
from routes.subject_routes import subject_router
from routes.chapter_routes import chapter_router
from routes.topic_routes import topic_router
from routes.content_routes import content_router
from routes.auth_routes import auth_router
from routes.oauth_routes import oauth_router
from routes.testimonial_routes import testimonial_router
from routes.image_routes import image_router
from routes.enrollment_routes import enrollment_router
from routes.learning_routes import learning_router
from routes.review_routes import review_router
from admin.routes import admin_router
from routes.utility_routes import utility_router
from routes.test_auth_routes import test_auth_router
from routes.quiz_routes import quiz_router
from routes.flashcard_routes import flashcard_router
from routes.export_routes import export_router

# Import rate limiter
from utils.rate_limiter import limiter, rate_limit_exceeded_handler

# Import origin validation middleware
from middleware.origin_validation_middleware import OriginValidationMiddleware

# CORS configuration
# Note: When allow_credentials=True, cannot use allow_origins=["*"]
# Must specify exact origins for cookie-based authentication
# SECURITY: Different origins for production vs development to prevent cookie theft
IS_PRODUCTION = os.environ.get('ENVIRONMENT', 'development') == 'production'

# Create FastAPI app with conditional docs
# Disable docs in production for security
app = FastAPI(
    title="Course Wagon API",
    description="API for Course Wagon application",
    version="1.0.0",
    lifespan=lifespan,
    docs_url=None if IS_PRODUCTION else "/docs",
    redoc_url=None if IS_PRODUCTION else "/redoc",
    openapi_url=None if IS_PRODUCTION else "/openapi.json"
)

# Add rate limiter state to app
app.state.limiter = limiter

# Add SlowAPI middleware
app.add_middleware(SlowAPIMiddleware)

# Add rate limit exceeded handler
app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)

if IS_PRODUCTION:
    # Production: ONLY allow production domains (NO localhost!)
    allowed_origins = [
        "https://coursewagon.gradientgeeks.com",
        "https://coursewagon.web.app"
    ]
    logger.info("CORS configured for PRODUCTION - localhost access disabled")
else:
    # Development: Allow localhost for local testing
    allowed_origins = [
        "http://localhost:4200",
        "http://127.0.0.1:4200",
        "https://coursewagon.gradientgeeks.com",
        "https://coursewagon.web.app"
    ]
    logger.info("CORS configured for DEVELOPMENT - localhost access enabled")

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,  # Required for HttpOnly cookies
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"],
    allow_headers=[
        "Content-Type",
        "Authorization",
        "X-Requested-With",
        "Accept",
        "Origin",
        "Cookie",
        "X-Skip-Cache"  # Allow cache control header for frontend cache bypassing
    ],
    expose_headers=["Set-Cookie"]
)

# Add origin validation middleware to restrict API access to allowed frontends
# This ensures public API endpoints are only accessible from trusted domains
app.add_middleware(OriginValidationMiddleware, allowed_origins=allowed_origins)

# Database error handling middleware
@app.middleware("http")
async def handle_database_errors(request, call_next):
    try:
        response = await call_next(request)
        return response
    except OperationalError as e:
        logger.error(f"Database operational error: {str(e)}")
        # Reset the database connection pool on operational errors
        from extensions import engine, SessionLocal
        engine.dispose()
        return JSONResponse(
            status_code=503,
            content={"error": "Database connection error. Please try again."}
        )
    except SQLAlchemyError as e:
        logger.error(f"SQLAlchemy error: {str(e)}")
        return JSONResponse(
            status_code=500,
            content={"error": "Database error occurred. Please try again."}
        )

# Global error handlers
@app.exception_handler(500)
async def handle_server_error(request, exc):
    logger.error(f"Internal server error: {str(exc)}")
    return JSONResponse(
        status_code=500,
        content={"error": "Internal server error", "details": str(exc)}
    )

@app.exception_handler(404)
async def handle_not_found(request, exc):
    return JSONResponse(
        status_code=404,
        content={"error": "Not found"}
    )

# Register routers with API prefix
app.include_router(course_router, prefix="/api")
app.include_router(subject_router, prefix="/api")
app.include_router(chapter_router, prefix="/api")
app.include_router(topic_router, prefix="/api")
app.include_router(content_router, prefix="/api")
app.include_router(auth_router, prefix="/api")
app.include_router(testimonial_router, prefix="/api")
app.include_router(image_router, prefix="/api")
app.include_router(enrollment_router, prefix="/api")
app.include_router(learning_router, prefix="/api")
app.include_router(review_router, prefix="/api")
app.include_router(admin_router, prefix="/api")
app.include_router(utility_router, prefix="/api")
if not IS_PRODUCTION:
    app.include_router(test_auth_router, prefix="/api")
app.include_router(oauth_router)
app.include_router(quiz_router)
app.include_router(flashcard_router)
app.include_router(export_router)

# Health check endpoint
@app.get("/health")
async def health_check():
    return {"status": "healthy", "version": APP_VERSION}




if __name__ == '__main__':
    import uvicorn
    port = int(os.environ.get('PORT', 8000))
    uvicorn.run(app, host='0.0.0.0', port=port)
