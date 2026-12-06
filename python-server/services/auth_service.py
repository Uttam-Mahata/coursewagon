import secrets
from repositories.user_repository import UserRepository
from utils.encryption import EncryptionService
from utils.email_validator import validate_email
from services.email_service import EmailService
from services.background_task_service import background_task_service
from middleware.auth_middleware import JWTAuth
from sqlalchemy.orm import Session
import logging

logger = logging.getLogger(__name__)

class AuthService:
    def __init__(self, db_session: Session = None):
        self.db_session = db_session
        self.user_repository = UserRepository(db_session)
        self.email_service = EmailService()
        try:
            self.encryption_service = EncryptionService()
        except ValueError as e:
            logger.warning(f"Encryption service not available: {str(e)}")
            self.encryption_service = None

    def _create_access_token(self, user_id: str):
        """Create access token using python-jose"""
        return JWTAuth.create_access_token(data={"sub": str(user_id)})

    def _create_refresh_token(self, user_id: str):
        """Create refresh token using python-jose"""
        return JWTAuth.create_refresh_token(data={"sub": str(user_id)})

    def refresh_token(self, user_id):
        user = self.user_repository.get_user_by_id(int(user_id) if isinstance(user_id, str) else user_id)
        if not user or not user.is_active:
            raise ValueError("Invalid user or inactive account")
        
        # Generate access token and ensure it's a string
        access_token = self._create_access_token(user.id)
        if isinstance(access_token, bytes):
            access_token = access_token.decode('utf-8')
        
        return access_token

    def update_user_profile(self, user_id, **kwargs):
        user = self.user_repository.get_user_by_id(user_id)
        if not user:
            raise ValueError("User not found")

        # Password is handled directly by the model
        return self.user_repository.update_user(user, **kwargs)

    # --- BYOK: Gemini API key management ---

    def set_gemini_api_key(self, user_id: int, api_key: str):
        """Encrypt and store the user's Gemini API key."""
        if not self.encryption_service:
            raise ValueError("Encryption is not configured on this server.")
        user = self.user_repository.get_user_by_id(user_id)
        if not user:
            raise ValueError("User not found")
        encrypted = self.encryption_service.encrypt(api_key.strip())
        return self.user_repository.update_user(user, encrypted_gemini_api_key=encrypted)

    def delete_gemini_api_key(self, user_id: int):
        """Remove the stored Gemini API key for a user."""
        user = self.user_repository.get_user_by_id(user_id)
        if not user:
            raise ValueError("User not found")
        return self.user_repository.update_user(user, encrypted_gemini_api_key=None)

    def get_gemini_api_key(self, user_id: int) -> str | None:
        """Decrypt and return the user's Gemini API key, or None if not set."""
        user = self.user_repository.get_user_by_id(user_id)
        if not user or not user.encrypted_gemini_api_key:
            return None
        if not self.encryption_service:
            return None
        return self.encryption_service.decrypt(user.encrypted_gemini_api_key)
    

    def is_admin(self, user_id):
        """Check if a user has admin privileges"""
        user = self.user_repository.get_user_by_id(user_id)
        if not user:
            return False
        return user.is_admin
    
    def get_all_users(self):
        """Admin: Get all users in the system"""
        return self.user_repository.get_all_users()
    
    def update_user_admin_status(self, admin_id, user_id, is_admin):
        """Update a user's admin status - only accessible by admins"""
        admin = self.user_repository.get_user_by_id(admin_id)
        if not admin or not admin.is_admin:
            raise ValueError("You don't have permission to perform this action")
            
        user = self.user_repository.get_user_by_id(user_id)
        if not user:
            raise ValueError("User not found")
            
        return self.user_repository.update_user(user, is_admin=is_admin)
    
    def update_user_active_status(self, admin_id, user_id, is_active):
        """Update a user's active status - only accessible by admins"""
        admin = self.user_repository.get_user_by_id(admin_id)
        if not admin or not admin.is_admin:
            raise ValueError("You don't have permission to perform this action")
            
        user = self.user_repository.get_user_by_id(user_id)
        if not user:
            raise ValueError("User not found")
            
        return self.user_repository.update_user(user, is_active=is_active)

    def authenticate_google_user(self, firebase_token, user_data):
        """Authenticate or register a user via Google Firebase token"""
        try:
            # Import Firebase Admin service
            from services.firebase_admin_service import firebase_admin_service
            
            # Verify the Firebase ID token
            firebase_user = firebase_admin_service.verify_id_token(firebase_token)
            if not firebase_user:
                raise ValueError("Invalid Firebase token")
            
            if firebase_user.get('provider') != 'google.com' or firebase_user.get('email_verified') is not True:
                raise ValueError("Sign in with a verified Google account.")

            # Extract email from verified token
            email = firebase_user.get('email')
            if not email:
                raise ValueError("Email is required from Google authentication")
            
            # Ensure email matches the user data (security check)
            if user_data.get('email') and user_data.get('email') != email:
                raise ValueError("Email mismatch between token and user data")
            
            logger.info(f"Firebase token verified for email: {email}")
            
            # Validate email deliverability (only for new users)
            user = self.user_repository.get_user_by_email(email)

            if not user:
                # Validate email before creating new user
                is_valid, error_message = validate_email(email, check_smtp=False)
                if not is_valid:
                    logger.warning(f"Email validation failed for Google user {email}: {error_message}")
                    raise ValueError(f"Invalid email address: {error_message}")

            if user:
                if not user.is_active:
                    raise ValueError("Your account has been deactivated. Please contact support for assistance.")

                # User exists, update last login and return auth data
                self.user_repository.update_last_login(user)
                
                # Update user info from verified Firebase data if available
                update_data = {} if user.email_verified else {"email_verified": True}
                firebase_name = firebase_user.get('name')
                if firebase_name and not user.first_name:
                    # Parse display name into first and last name
                    name_parts = firebase_name.split(' ', 1)
                    update_data['first_name'] = name_parts[0]
                    if len(name_parts) > 1:
                        update_data['last_name'] = name_parts[1]
                
                if update_data:
                    self.user_repository.update_user(user, **update_data)
                
                logger.info(f"Google login successful for existing user: {email}")
            else:
                # Create new user from verified Firebase data
                firebase_name = firebase_user.get('name') or user_data.get('displayName', '')
                name_parts = firebase_name.split(' ', 1) if firebase_name else ['', '']
                first_name = name_parts[0] if name_parts else ''
                last_name = name_parts[1] if len(name_parts) > 1 else ''
                
                # Satisfy the existing non-null password columns for Google accounts.
                random_password = secrets.token_urlsafe(32)
                
                user = self.user_repository.create_user(
                    email=email,
                    password=random_password,
                    first_name=first_name,
                    last_name=last_name,
                    email_verified=True
                )
                
                logger.info(f"Google registration successful for new user: {email}")

                try:
                    background_task_service.send_email_async(
                        self.email_service,
                        'send_welcome_email',
                        user
                    )
                    self.user_repository.update_user(user, welcome_email_sent=True)
                except Exception as e:
                    logger.error(f"Failed to schedule Google user welcome email: {e}")

            # Generate JWT tokens
            access_token = self._create_access_token(user.id)
            refresh_token = self._create_refresh_token(user.id)
            
            # Ensure tokens are strings, not bytes
            if isinstance(access_token, bytes):
                access_token = access_token.decode('utf-8')
            if isinstance(refresh_token, bytes):
                refresh_token = refresh_token.decode('utf-8')
            
            return {
                'access_token': access_token,
                'refresh_token': refresh_token,
                'user': user.to_dict()
            }
            
        except Exception as e:
            logger.error(f"Google authentication error: {str(e)}")
            raise ValueError(f"Google authentication failed: {str(e)}")
