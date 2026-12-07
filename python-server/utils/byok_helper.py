import logging
from typing import Optional
from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)


def get_user_gemini_key(user_id: int, db) -> Optional[str]:
    """Return the decrypted Gemini API key for a user, or None if not set."""
    try:
        from repositories.user_repository import UserRepository
        from utils.encryption import EncryptionService

        user_repo = UserRepository(db)
        user = user_repo.get_user_by_id(user_id)
        if not user or not user.encrypted_gemini_api_key:
            return None
        enc = EncryptionService()
        return enc.decrypt(user.encrypted_gemini_api_key)
    except Exception as e:
        logger.warning(f"Could not retrieve user Gemini key for user {user_id}: {str(e)}")
        return None


def get_user_llm_provider(user_id: int, db) -> str:
    """Return the user's configured LLM provider ('gemini' or 'agy'), falling back to Config.LLM_PROVIDER."""
    from config import Config

    default_provider = Config.LLM_PROVIDER or "gemini"
    try:
        from repositories.user_repository import UserRepository

        user = UserRepository(db).get_user_by_id(user_id)
        provider = (getattr(user, "llm_provider", None) or "").strip().lower()
        if provider in ("gemini", "agy"):
            return provider
    except Exception as e:
        logger.warning(f"Could not retrieve user LLM provider for user {user_id}: {str(e)}")
    return default_provider


def get_required_api_key(
    current_user_id: int = Depends(lambda: None),  # replaced at import time below
    db: Session = Depends(lambda: None),
) -> str:
    """FastAPI dependency — resolves user's API key or raises 403."""
    key = get_user_gemini_key(current_user_id, db)
    if not key:
        raise HTTPException(
            status_code=403,
            detail="Gemini API key not configured. Add your key in Profile → API Key."
        )
    return key


# Re-declare with real FastAPI dependencies (avoids circular imports at module level)
def _build_required_api_key_dep():
    from middleware.auth_middleware import get_current_user_id
    from extensions import get_db

    def _dep(
        current_user_id: int = Depends(get_current_user_id),
        db: Session = Depends(get_db),
    ) -> str:
        from utils.llm_provider import set_current_llm_provider

        provider_name = get_user_llm_provider(current_user_id, db)
        set_current_llm_provider(provider_name)

        key = get_user_gemini_key(current_user_id, db)
        if not key:
            if provider_name == "agy":
                return ""
            raise HTTPException(
                status_code=403,
                detail="Gemini API key not configured. Add your key in Profile → API Key."
            )
        return key

    return _dep


# Callable dependency — import and use directly in route signatures
get_required_api_key = _build_required_api_key_dep()
