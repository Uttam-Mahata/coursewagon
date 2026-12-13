"""Provider factory for switching between Gemini ADK and headless agy CLI."""

from abc import ABC, abstractmethod
import base64
from contextvars import ContextVar
import json
import logging
import os
from pathlib import Path
import re
import subprocess
import tempfile
from typing import TYPE_CHECKING, Any, Callable, Optional, Type

import requests

if TYPE_CHECKING:
    from pydantic import BaseModel

from config import Config

logger = logging.getLogger(__name__)

_current_llm_provider: ContextVar[Optional[str]] = ContextVar("current_llm_provider", default=None)


class QuotaExhaustedError(RuntimeError):
    """Raised when an upstream LLM/image model reports HTTP 429 / quota exhaustion."""

    def __init__(self, message: str, retry_after_seconds: int = 1800):
        super().__init__(message)
        self.retry_after_seconds = max(60, int(retry_after_seconds))


def parse_retry_after_seconds(text: str, default_seconds: int = 1800) -> int:
    """Extract reset delay like '4h10m43s' or '90s' from a quota error message."""
    if not text:
        return default_seconds
    match = re.search(
        r"(?:(\d+)h)?(?:(\d+)m)?(\d+)s",
        text,
        re.IGNORECASE,
    )
    if not match:
        return default_seconds
    hours = int(match.group(1) or 0)
    minutes = int(match.group(2) or 0)
    seconds = int(match.group(3) or 0)
    total = hours * 3600 + minutes * 60 + seconds
    return max(60, total + 60) if total > 0 else default_seconds


def set_current_llm_provider(provider_name: Optional[str]) -> None:
    """Bind the active request's resolved LLM provider to the current execution context."""
    normalized = provider_name.strip().lower() if provider_name else None
    _current_llm_provider.set(normalized)


def get_current_llm_provider() -> Optional[str]:
    """Return the active request's resolved LLM provider, if set."""
    return _current_llm_provider.get()


def _build_content_prompt(context_data: dict) -> str:
    """Build the topic content generation prompt from context metadata."""
    from agents.content_agents import get_content_mode_guidance

    mode, guidance = get_content_mode_guidance(context_data.get("content_mode"))
    return (
        "Please generate content for the following context:\n"
        f"Course: {context_data.get('course_name')}\n"
        f"Subject: {context_data.get('subject_name')}\n"
        f"Chapter: {context_data.get('chapter_name')}\n"
        f"Topic: {context_data.get('topic_name')}\n"
        f"Topic ID: {context_data.get('topic_id')}\n"
        f"Content Mode: {mode}\n\n"
        f"Mode Guidance:\n{guidance}\n\n"
        "Produce a comprehensive tutorial and detailed content."
    )


def build_course_image_prompt(course_name: str, course_description: Optional[str] = None) -> str:
    """Build the prompt for generating a course cover image."""
    prompt = f"Create a professional, educational 3D rendered cover image for a course titled '{course_name}'."
    if course_description:
        shortened_desc = course_description[:200] + ("..." if len(course_description) > 200 else "")
        prompt += f" The course is about: {shortened_desc}"
    prompt += " The image should be vibrant, inspiring, with subtle educational symbols, and suitable as a course thumbnail."
    return prompt


def build_subject_image_prompt(subject_name: str, course_name: Optional[str] = None) -> str:
    """Build the prompt for generating a subject cover image."""
    if course_name:
        prompt = (
            f"Create a professional, educational 3D rendered cover image for a subject titled "
            f"'{subject_name}' which is part of a course about '{course_name}'."
        )
    else:
        prompt = f"Create a professional, educational 3D rendered cover image for a subject titled '{subject_name}'."
    prompt += " The image should be visually appealing, contain relevant educational symbols, and be suitable for an e-learning platform."
    return prompt


class LLMProvider(ABC):
    """Abstract base class for CourseWagon LLM generation providers."""

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key

    @abstractmethod
    def generate_structured(
        self,
        prompt: str,
        instruction: str,
        output_schema: Type["BaseModel"],
        agent_factory: Optional[Callable[..., Any]] = None,
    ) -> str:
        """Generate a JSON string conforming to output_schema."""

    @abstractmethod
    def generate_content(self, context_data: dict) -> str:
        """Generate detailed Markdown tutorial content for a topic."""

    @abstractmethod
    def generate_image(self, prompt: str, prefix: str = "image") -> Optional[bytes]:
        """Generate an image for the given prompt and return raw bytes, or None."""


class GeminiADKProvider(LLMProvider):
    """Uses Google ADK agents with the caller's Gemini API key."""

    def __init__(self, api_key: Optional[str] = None, model_name: str = "gemini-2.5-flash-lite"):
        super().__init__(api_key=api_key)
        self.model_name = model_name

    def generate_structured(
        self,
        prompt: str,
        instruction: str,
        output_schema: Type["BaseModel"],
        agent_factory: Optional[Callable[..., Any]] = None,
    ) -> str:
        from google.adk.agents import LlmAgent
        from utils.async_helper import run_agent_with_prompt

        if agent_factory is not None:
            agent = agent_factory(api_key=self.api_key)
        else:
            model: Any = self.model_name
            if self.api_key:
                from utils.user_gemini_model import UserKeyGemini
                model = UserKeyGemini(model=self.model_name, api_key=self.api_key)
            agent = LlmAgent(
                name="StructuredGenerator",
                model=model,
                instruction=instruction,
                output_schema=output_schema,
            )
        result = run_agent_with_prompt(agent, prompt)
        return str(result) if result else ""

    def generate_content(self, context_data: dict) -> str:
        from agents.content_agents import get_content_pipeline
        from utils.async_helper import run_agent_with_prompt

        pipeline = get_content_pipeline(
            model_name=self.model_name,
            api_key=self.api_key,
            content_mode=context_data.get("content_mode", "auto"),
        )
        result = run_agent_with_prompt(pipeline, _build_content_prompt(context_data))
        return str(result) if result else ""

    def generate_image(self, prompt: str, prefix: str = "image", raise_on_quota: bool = False) -> Optional[bytes]:
        from utils.gemini_image_generation_helper import GeminiImageGenerator

        if not self.api_key:
            logger.error("Cannot generate image: No API key available")
            return None
        return GeminiImageGenerator(api_key=self.api_key)._generate_image(prompt, prefix=prefix)


class AgyCLIProvider(LLMProvider):
    """Uses headless `agy -p --dangerously-skip-permissions` (local or via remote agy-runner)."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        agy_bin: Optional[str] = None,
        model: Optional[str] = None,
        timeout_seconds: Optional[int] = None,
        runner_url: Optional[str] = None,
        runner_token: Optional[str] = None,
    ):
        super().__init__(api_key=api_key)
        self.agy_bin = agy_bin or Config.AGY_BIN
        self.model = model if model is not None else Config.AGY_MODEL
        self.timeout_seconds = timeout_seconds or Config.AGY_TIMEOUT_SECONDS
        self.runner_url = (runner_url if runner_url is not None else Config.AGY_RUNNER_URL).rstrip("/")
        self.runner_token = runner_token if runner_token is not None else Config.AGY_RUNNER_TOKEN

    def _runner_headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.runner_token:
            headers["Authorization"] = f"Bearer {self.runner_token}"
        return headers

    def _run_remote_agy(
        self,
        endpoint: str,
        body: dict[str, Any],
    ) -> dict[str, Any]:
        resp = requests.post(
            f"{self.runner_url}{endpoint}",
            json=body,
            headers=self._runner_headers(),
            timeout=self.timeout_seconds + 15,
        )
        if resp.status_code == 429 or "resource_exhausted" in resp.text.lower() or "quota" in resp.text.lower():
            retry_after = parse_retry_after_seconds(resp.text)
            raise QuotaExhaustedError(
                f"agy-runner HTTP {resp.status_code}: {resp.text[:500]}",
                retry_after_seconds=retry_after,
            )
        if resp.status_code != 200:
            raise RuntimeError(f"agy-runner HTTP {resp.status_code}: {resp.text[:500]}")
        payload = resp.json()
        if payload.get("status") != "SUCCESS":
            raise RuntimeError(f"agy-runner returned non-success status: {payload}")
        return payload

    def _run_agy(
        self,
        prompt: str,
        output_schema: Optional[Type["BaseModel"]] = None,
        extra_args: Optional[list[str]] = None,
    ) -> str:
        if self.runner_url:
            body: dict[str, Any] = {
                "prompt": prompt,
                "model": self.model,
                "timeout_seconds": self.timeout_seconds,
            }
            if output_schema is not None:
                body["json_schema"] = output_schema.model_json_schema()
            payload = self._run_remote_agy("/run", body)
            response = payload.get("response", "")
            if isinstance(response, (dict, list)):
                return json.dumps(response)
            return str(response).strip()

        cmd = [
            self.agy_bin,
            "-p",
            prompt,
            "--dangerously-skip-permissions",
            "--disable-slash-commands",
            "--output-format",
            "json",
        ]
        if extra_args:
            cmd.extend(extra_args)
        if self.model:
            cmd.extend(["--model", self.model])
        if output_schema is not None:
            cmd.extend(["--json-schema", json.dumps(output_schema.model_json_schema())])

        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=self.timeout_seconds,
            check=False,
        )
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or "").strip()
            raise RuntimeError(f"agy CLI failed (exit {proc.returncode}): {err}")

        raw_stdout = (proc.stdout or "").strip()
        if not raw_stdout:
            raise RuntimeError("agy CLI returned empty output")

        # Parse the last JSON line in case any diagnostic lines precede it
        last_line = raw_stdout.splitlines()[-1]
        payload = json.loads(last_line)
        if payload.get("status") != "SUCCESS":
            raise RuntimeError(f"agy CLI returned non-success status: {payload}")

        response = payload.get("response", "")
        if isinstance(response, (dict, list)):
            return json.dumps(response)
        return str(response).strip()

    def generate_structured(
        self,
        prompt: str,
        instruction: str,
        output_schema: Type["BaseModel"],
        agent_factory: Optional[Callable[..., Any]] = None,
    ) -> str:
        combined_prompt = (
            f"{instruction.strip()}\n\n"
            f"Task:\n{prompt.strip()}\n\n"
            "Respond strictly with JSON matching the requested schema."
        )
        return self._run_agy(combined_prompt, output_schema=output_schema)

    def generate_content(self, context_data: dict) -> str:
        from agents.content_agents import (
            WRITER_INSTRUCTION,
            REVIEWER_INSTRUCTION,
            get_content_mode_guidance,
        )

        _, mode_guidance = get_content_mode_guidance(context_data.get("content_mode"))
        combined_prompt = (
            f"{WRITER_INSTRUCTION.strip()}\n\n"
            f"Discipline-Specific Mode Guidance:\n{mode_guidance}\n\n"
            f"Review checklist:\n{REVIEWER_INSTRUCTION.strip()}\n\n"
            f"{_build_content_prompt(context_data)}\n\n"
            "Return only the final polished Markdown content."
        )
        return self._run_agy(combined_prompt)

    def generate_image(self, prompt: str, prefix: str = "image", raise_on_quota: bool = False) -> Optional[bytes]:
        safe_prefix = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in prefix) or "image"
        try:
            if self.runner_url:
                payload = self._run_remote_agy(
                    "/generate-image",
                    {
                        "prompt": prompt,
                        "prefix": safe_prefix,
                        "model": self.model,
                        "timeout_seconds": self.timeout_seconds,
                    },
                )
                image_b64 = payload.get("image_b64")
                return base64.b64decode(image_b64) if image_b64 else None

            with tempfile.TemporaryDirectory(prefix="agy_img_") as tmp_dir:
                target_path = Path(tmp_dir) / f"{safe_prefix}.png"
                image_prompt = (
                    f"Use your native generate_image tool to create an image for this prompt:\n{prompt}\n\n"
                    f"Save the generated image file to: {target_path}\n"
                    "Reply with only the saved file path."
                )
                resp_text = self._run_agy(image_prompt, extra_args=["--add-dir", tmp_dir])

                if target_path.is_file():
                    return target_path.read_bytes()

                for ext in ("*.png", "*.jpg", "*.jpeg", "*.webp"):
                    matches = list(Path(tmp_dir).rglob(ext))
                    if matches:
                        return matches[0].read_bytes()

                low = (resp_text or "").lower()
                if "resource_exhausted" in low or "429" in low or "quota" in low:
                    raise QuotaExhaustedError(
                        f"agy image quota exhausted: {(resp_text or '')[:300]}",
                        retry_after_seconds=parse_retry_after_seconds(resp_text or ""),
                    )

                logger.warning("agy CLI completed image generation but no image file was found in %s", tmp_dir)
                return None
        except QuotaExhaustedError as qe:
            logger.warning(f"Image generation quota exhausted: {qe}")
            if raise_on_quota:
                raise
            return None
        except Exception as e:
            logger.error(f"Error generating image via agy CLI: {str(e)}")
            return None


class ImageGeneratorAdapter:
    """Uniform course/subject image generator backed by an LLMProvider."""

    def __init__(self, provider: LLMProvider):
        self.provider = provider

    def generate_course_image(self, course_name: str, course_description: Optional[str] = None) -> Optional[bytes]:
        try:
            prompt = build_course_image_prompt(course_name, course_description)
            return self.provider.generate_image(prompt, prefix=f"course_{course_name.replace(' ', '_')}")
        except Exception as e:
            logger.error(f"Error generating course image: {str(e)}")
            return None

    def generate_subject_image(self, subject_name: str, course_name: Optional[str] = None) -> Optional[bytes]:
        try:
            prompt = build_subject_image_prompt(subject_name, course_name)
            return self.provider.generate_image(prompt, prefix=f"subject_{subject_name.replace(' ', '_')}")
        except Exception as e:
            logger.error(f"Error generating subject image: {str(e)}")
            return None


class LLMProviderFactory:
    """Factory that resolves the configured LLM provider."""

    _PROVIDERS: dict[str, Type[LLMProvider]] = {
        "gemini": GeminiADKProvider,
        "agy": AgyCLIProvider,
    }

    @classmethod
    def get_provider(
        cls,
        provider_name: Optional[str] = None,
        api_key: Optional[str] = None,
    ) -> LLMProvider:
        name = (provider_name or get_current_llm_provider() or Config.LLM_PROVIDER or "gemini").strip().lower()
        provider_cls = cls._PROVIDERS.get(name)
        if provider_cls is None:
            supported = ", ".join(sorted(cls._PROVIDERS))
            raise ValueError(f"Unsupported LLM provider '{name}'. Expected one of: {supported}")
        return provider_cls(api_key=api_key)

    @classmethod
    def get_image_generator(
        cls,
        provider_name: Optional[str] = None,
        api_key: Optional[str] = None,
    ) -> ImageGeneratorAdapter:
        provider = cls.get_provider(provider_name=provider_name, api_key=api_key)
        return ImageGeneratorAdapter(provider)
