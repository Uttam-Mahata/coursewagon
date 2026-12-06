"""Google OAuth2 (Client ID / Client Secret) login and callback routes."""

import base64
import hashlib
import hmac
import json
import logging
import secrets
import time
from typing import Optional
from urllib.parse import urlencode

import requests
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from config import Config
from extensions import get_db
from routes.auth_routes import get_auth_service, set_auth_cookies
from services.auth_service import AuthService

logger = logging.getLogger(__name__)

oauth_router = APIRouter(prefix="/oauth", tags=["oauth"])

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v3/userinfo"
STATE_TTL_SECONDS = 600


def _state_secret() -> bytes:
    secret = Config.JWT_SECRET_KEY or Config.SECRET_KEY or "coursewagon-oauth-state"
    return secret.encode("utf-8")


def _sanitize_return_url(return_url: Optional[str]) -> str:
    if return_url and return_url.startswith("/") and not return_url.startswith("//"):
        return return_url
    return "/home"


def _create_signed_state(return_url: str) -> str:
    payload = {
        "nonce": secrets.token_urlsafe(16),
        "exp": int(time.time()) + STATE_TTL_SECONDS,
        "return_url": _sanitize_return_url(return_url),
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(_state_secret(), b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def _verify_signed_state(state: str) -> dict:
    if not state or "." not in state:
        raise ValueError("Invalid OAuth state")
    b64, sig = state.rsplit(".", 1)
    expected_sig = hmac.new(_state_secret(), b64.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected_sig):
        raise ValueError("Invalid OAuth state signature")
    padded = b64 + "=" * (-len(b64) % 4)
    payload = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
    if int(payload.get("exp", 0)) < int(time.time()):
        raise ValueError("OAuth state expired")
    return payload


def _frontend_error_redirect(message: str) -> RedirectResponse:
    base = (Config.FRONTEND_URL or "https://coursewagon.gradientgeeks.com").rstrip("/")
    query = urlencode({"oauth_error": message})
    return RedirectResponse(url=f"{base}/auth?{query}", status_code=302)


@oauth_router.get("/google/login")
async def google_oauth_login(return_url: Optional[str] = "/home"):
    """Redirect the user to Google's OAuth 2.0 consent screen."""
    if not Config.GOOGLE_CLIENT_ID or not Config.GOOGLE_CLIENT_SECRET:
        raise HTTPException(status_code=500, detail="Google OAuth is not configured on the server.")

    state = _create_signed_state(_sanitize_return_url(return_url))
    params = urlencode({
        "client_id": Config.GOOGLE_CLIENT_ID,
        "redirect_uri": Config.GOOGLE_OAUTH_REDIRECT_URI,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "access_type": "offline",
        "prompt": "select_account",
    })
    return RedirectResponse(url=f"{GOOGLE_AUTH_URL}?{params}", status_code=302)


@oauth_router.get("/google/callback")
async def google_oauth_callback(
    code: Optional[str] = None,
    state: Optional[str] = None,
    error: Optional[str] = None,
    db: Session = Depends(get_db),
    auth_service: AuthService = Depends(get_auth_service),
):
    """Handle Google's OAuth 2.0 callback, mint app JWT cookies, and redirect to frontend."""
    if error:
        logger.warning(f"Google OAuth returned error: {error}")
        return _frontend_error_redirect("Google sign-in was cancelled or denied.")

    if not code or not state:
        return _frontend_error_redirect("Missing authorization code or state.")

    if not Config.GOOGLE_CLIENT_ID or not Config.GOOGLE_CLIENT_SECRET:
        return _frontend_error_redirect("Google OAuth is not configured on the server.")

    try:
        state_payload = _verify_signed_state(state)
    except ValueError as e:
        logger.warning(f"Google OAuth state verification failed: {e}")
        return _frontend_error_redirect("Invalid or expired OAuth session. Please try again.")

    try:
        token_resp = requests.post(
            GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": Config.GOOGLE_CLIENT_ID,
                "client_secret": Config.GOOGLE_CLIENT_SECRET,
                "redirect_uri": Config.GOOGLE_OAUTH_REDIRECT_URI,
                "grant_type": "authorization_code",
            },
            timeout=15,
        )
        if token_resp.status_code != 200:
            logger.error(f"Google token exchange failed ({token_resp.status_code}): {token_resp.text}")
            return _frontend_error_redirect("Failed to exchange Google authorization code.")

        google_access_token = token_resp.json().get("access_token")
        if not google_access_token:
            return _frontend_error_redirect("Google token response did not include an access token.")

        userinfo_resp = requests.get(
            GOOGLE_USERINFO_URL,
            headers={"Authorization": f"Bearer {google_access_token}"},
            timeout=15,
        )
        if userinfo_resp.status_code != 200:
            logger.error(f"Google userinfo fetch failed ({userinfo_resp.status_code}): {userinfo_resp.text}")
            return _frontend_error_redirect("Failed to fetch Google user profile.")

        userinfo = userinfo_resp.json()
        if userinfo.get("email_verified") is not True or not userinfo.get("email"):
            return _frontend_error_redirect("Sign in with a verified Google account.")

        result = auth_service.authenticate_google_oauth_user(
            email=userinfo["email"],
            full_name=userinfo.get("name", ""),
        )

        base = (Config.FRONTEND_URL or "https://coursewagon.gradientgeeks.com").rstrip("/")
        return_url = _sanitize_return_url(state_payload.get("return_url"))
        query = urlencode({"oauth": "success", "returnUrl": return_url})
        redirect = RedirectResponse(url=f"{base}/auth?{query}", status_code=302)
        set_auth_cookies(
            response=redirect,
            access_token=result["access_token"],
            refresh_token=result["refresh_token"],
        )
        return redirect

    except ValueError as e:
        logger.warning(f"Google OAuth validation error: {e}")
        return _frontend_error_redirect(str(e))
    except Exception as e:
        logger.error(f"Google OAuth callback error: {e}", exc_info=True)
        return _frontend_error_redirect("Google sign-in failed. Please try again later.")
