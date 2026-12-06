"""
Thread-safe per-user Gemini model for BYOK support.

Google ADK's LlmAgent accepts model: Union[str, BaseLlm]. By passing a
UserKeyGemini instance instead of a model name string, we override the
internal genai.Client to use the user's stored API key — no environment
variable needed, no global state mutation.
"""
from google.adk.models.google_llm import Gemini
from google import genai
from functools import cached_property
import logging

logger = logging.getLogger(__name__)


class UserKeyGemini(Gemini):
    """Gemini model subclass that uses a per-user API key."""

    def __init__(self, model: str, api_key: str, **kwargs):
        super().__init__(model=model, **kwargs)
        self._user_api_key = api_key

    @cached_property
    def api_client(self) -> genai.Client:
        logger.debug("Initialising genai.Client with user-provided API key")
        return genai.Client(api_key=self._user_api_key)
