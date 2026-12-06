from fastapi import APIRouter, HTTPException, Depends, Response, Request
from pydantic import BaseModel
from typing import Optional
from sqlalchemy.orm import Session
from repositories.user_repository import UserRepository
from services.auth_service import AuthService
from middleware.auth_middleware import get_current_user_id, JWTAuth
from extensions import get_db
from utils.rate_limiter import limiter, get_auth_rate_limit
import logging
from dotenv import load_dotenv
load_dotenv()

logger = logging.getLogger(__name__)

# Cookie configuration
# For cross-site cookies (frontend on different domain than backend), we need:
# - SameSite='none' to allow cross-site cookies
# - Secure=True (required when SameSite='none', works because both frontend and backend use HTTPS)
COOKIE_SECURE = True  # Always True for production (HTTPS required for cross-site cookies)
COOKIE_SAMESITE = 'none'  # Allow cross-site cookies (frontend and backend on different domains)

# Create FastAPI router
auth_router = APIRouter(prefix="/auth", tags=["authentication"])

# Dependency injection helpers
def get_auth_service(db: Session = Depends(get_db)):
    return AuthService(db)

def set_auth_cookies(response: Response, access_token: str, refresh_token: str):
    """
    Set secure HttpOnly cookies for authentication tokens

    Args:
        response: FastAPI Response object
        access_token: JWT access token
        refresh_token: JWT refresh token
    """
    response.set_cookie(
        key="access_token",
        value=access_token,
        max_age=3600,
        httponly=True,  # Cannot be accessed by JavaScript
        secure=COOKIE_SECURE,  # Only send over HTTPS in production
        samesite=COOKIE_SAMESITE,  # CSRF protection
        path="/"
    )

    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        max_age=604800,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite=COOKIE_SAMESITE,
        path="/api/auth/refresh"  # Only sent to refresh endpoint
    )

    logger.debug("Auth cookies set")

def clear_auth_cookies(response: Response):
    """Clear authentication cookies on logout"""
    # Must match the same attributes used when setting cookies
    response.delete_cookie(
        key="access_token",
        path="/",
        secure=COOKIE_SECURE,
        samesite=COOKIE_SAMESITE
    )
    response.delete_cookie(
        key="refresh_token",
        path="/api/auth/refresh",
        secure=COOKIE_SECURE,
        samesite=COOKIE_SAMESITE
    )
    logger.debug("Auth cookies cleared")

# Pydantic models for request/response validation
class GoogleAuth(BaseModel):
    firebase_token: str
    user_data: dict

class ProfileUpdate(BaseModel):
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    bio: Optional[str] = None
    role: Optional[str] = None

class ApiKeyUpdate(BaseModel):
    api_key: str

@auth_router.post('/refresh')
@limiter.limit(get_auth_rate_limit("refresh_token"))
async def refresh_token_endpoint(request: Request, response: Response, db: Session = Depends(get_db)):
    """
    Refresh access token using refresh token from HttpOnly cookie
    """
    try:
        # Get refresh token from cookie
        refresh_token = request.cookies.get('refresh_token')
        if not refresh_token:
            raise HTTPException(status_code=401, detail='Refresh token not found')

        # Verify refresh token
        try:
            user_id = JWTAuth.verify_token(refresh_token)
        except Exception as e:
            logger.error(f"Refresh token verification failed: {str(e)}")
            raise HTTPException(status_code=401, detail='Invalid or expired refresh token')

        # Generate new access token
        auth_service = AuthService(db)
        new_access_token = auth_service.refresh_token(user_id)

        # Set new access token in cookie
        response.set_cookie(
            key="access_token",
            value=new_access_token,
            max_age=3600,  # 1 hour
            httponly=True,
            secure=COOKIE_SECURE,
            samesite=COOKIE_SAMESITE,
            path="/"
        )

        return {'message': 'Token refreshed successfully'}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Token refresh error: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail='Token refresh failed')

@auth_router.get('/profile')
async def get_profile(
    current_user_id: int = Depends(get_current_user_id), 
    db: Session = Depends(get_db)
):
    try:
        user_repo = UserRepository(db)
        user = user_repo.get_user_by_id(current_user_id)
        return user.to_dict()
    except Exception as e:
        raise HTTPException(status_code=500, detail='Internal server error')

@auth_router.put('/profile')
async def update_profile(
    profile_data: ProfileUpdate,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db)
):
    try:
        auth_service = AuthService(db)
        user = auth_service.update_user_profile(
            current_user_id,
            **profile_data.dict(exclude_unset=True)
        )
        return {
            'message': 'Profile updated successfully',
            'user': user.to_dict()
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@auth_router.post('/api-key')
async def set_api_key(
    key_data: ApiKeyUpdate,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db)
):
    """Store an encrypted Gemini API key for the authenticated user (BYOK)."""
    try:
        if not key_data.api_key or not key_data.api_key.strip():
            raise HTTPException(status_code=400, detail={'error': 'API key cannot be empty.'})
        auth_service = AuthService(db)
        user = auth_service.set_gemini_api_key(current_user_id, key_data.api_key)
        return {'message': 'API key saved successfully.', 'user': user.to_dict()}
    except ValueError as e:
        raise HTTPException(status_code=400, detail={'error': str(e)})
    except Exception as e:
        logger.error(f"Error saving API key: {str(e)}")
        raise HTTPException(status_code=500, detail={'error': 'Failed to save API key.'})


@auth_router.delete('/api-key')
async def delete_api_key(
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db)
):
    """Remove the stored Gemini API key for the authenticated user."""
    try:
        auth_service = AuthService(db)
        user = auth_service.delete_gemini_api_key(current_user_id)
        return {'message': 'API key removed successfully.', 'user': user.to_dict()}
    except ValueError as e:
        raise HTTPException(status_code=400, detail={'error': str(e)})
    except Exception as e:
        logger.error(f"Error removing API key: {str(e)}")
        raise HTTPException(status_code=500, detail={'error': 'Failed to remove API key.'})


@auth_router.post('/logout')
async def logout(response: Response):
    """Logout user by clearing auth cookies"""
    try:
        clear_auth_cookies(response)
        return {'message': 'Logged out successfully'}
    except Exception as e:
        logger.error(f"Logout error: {str(e)}")
        raise HTTPException(status_code=500, detail='Logout failed')

@auth_router.post('/google-auth')
async def google_auth(
    google_data: GoogleAuth,
    response: Response,
    db: Session = Depends(get_db),
    auth_service: AuthService = Depends(get_auth_service)
):
    """Handle Google authentication via Firebase token"""
    if not google_data.firebase_token or not google_data.user_data:
        raise HTTPException(status_code=400, detail={'error': 'Google sign-in failed. Please try again.'})

    try:

        # Verify the Firebase token and process Google authentication
        result = auth_service.authenticate_google_user(google_data.firebase_token, google_data.user_data)

        logger.info(f"Google authentication successful for: {result['user']['email']}")

        # Set HttpOnly cookies with tokens
        set_auth_cookies(
            response=response,
            access_token=result['access_token'],
            refresh_token=result['refresh_token']
        )

        # Return user data only (tokens are in cookies)
        return {
            'user': result['user'],
            'message': 'Google authentication successful'
        }

    except ValueError as e:
        logger.error(f"Google auth validation error: {str(e)}")
        raise HTTPException(status_code=400, detail={'error': str(e)})
    except Exception as e:
        logger.error(f"Google auth error: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail={'error': 'Google sign-in failed. Please try again later.'})
