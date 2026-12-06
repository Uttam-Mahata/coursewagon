# services/adk_content_service.py
import logging
from utils.llm_provider import LLMProviderFactory

logger = logging.getLogger(__name__)


class ADKContentService:
    def __init__(self):
        self.model_name = "gemini-2.5-flash-lite"

    def generate_content(self, context_data: dict, api_key: str = None) -> str:
        """
        Generates content using the configured LLM provider (Gemini ADK or headless agy CLI).

        Args:
            context_data: Dictionary containing topic, chapter, subject, course details.

        Returns:
            Generated Markdown content.
        """
        try:
            provider = LLMProviderFactory.get_provider(api_key=api_key)
            return provider.generate_content(context_data)

        except Exception as e:
            logger.error(f"Error in content generation: {str(e)}", exc_info=True)
            raise
