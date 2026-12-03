"""Configurable external/local LLM client with graceful deterministic fallback."""

import json
import logging
from typing import Any, Dict, Optional

import httpx

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)


class LLMService:
    """Provider-agnostic LLM wrapper supporting OpenAI, Groq, Gemini, and Ollama."""

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()

    @property
    def is_available(self) -> bool:
        """True if an LLM provider is configured and ready."""
        return self.settings.llm_configured

    def generate_text(
        self, system_prompt: str, user_prompt: str, timeout: float = 30.0
    ) -> Optional[str]:
        """Call configured LLM provider and return raw text, or None if unavailable/failed."""
        if not self.is_available:
            return None

        provider = self.settings.llm_provider.strip().lower()
        model = self.settings.llm_model.strip()
        api_key = self.settings.llm_api_key.strip()
        temperature = self.settings.llm_temperature

        try:
            with httpx.Client(timeout=timeout) as client:
                if provider in ("openai", "groq"):
                    base_url = self.settings.llm_base_url.strip() or (
                        "https://api.groq.com/openai/v1"
                        if provider == "groq"
                        else "https://api.openai.com/v1"
                    )
                    resp = client.post(
                        f"{base_url.rstrip('/')}/chat/completions",
                        headers={"Authorization": f"Bearer {api_key}"},
                        json={
                            "model": model,
                            "temperature": temperature,
                            "messages": [
                                {"role": "system", "content": system_prompt},
                                {"role": "user", "content": user_prompt},
                            ],
                        },
                    )
                    resp.raise_for_status()
                    data = resp.json()
                    return data["choices"][0]["message"]["content"]

                if provider == "gemini":
                    url = (
                        f"https://generativelanguage.googleapis.com/v1beta/models/"
                        f"{model}:generateContent?key={api_key}"
                    )
                    resp = client.post(
                        url,
                        json={
                            "systemInstruction": {"parts": [{"text": system_prompt}]},
                            "contents": [{"parts": [{"text": user_prompt}]}],
                            "generationConfig": {"temperature": temperature},
                        },
                    )
                    resp.raise_for_status()
                    data = resp.json()
                    return data["candidates"][0]["content"]["parts"][0]["text"]

                if provider == "ollama":
                    base_url = self.settings.llm_base_url.strip() or "http://localhost:11434"
                    resp = client.post(
                        f"{base_url.rstrip('/')}/api/chat",
                        json={
                            "model": model,
                            "stream": False,
                            "options": {"temperature": temperature},
                            "messages": [
                                {"role": "system", "content": system_prompt},
                                {"role": "user", "content": user_prompt},
                            ],
                        },
                    )
                    resp.raise_for_status()
                    return resp.json()["message"]["content"]

        except Exception as exc:
            logger.warning("LLM call failed (%s): %s", provider, exc)
            return None

        return None

    def generate_json(
        self, system_prompt: str, user_prompt: str, timeout: float = 30.0
    ) -> Optional[Dict[str, Any]]:
        """Call LLM and parse JSON block from response."""
        raw = self.generate_text(system_prompt, user_prompt, timeout=timeout)
        if not raw:
            return None
        text = raw.strip()
        if "```json" in text:
            text = text.split("```json", 1)[1].split("```", 1)[0].strip()
        elif "```" in text:
            text = text.split("```", 1)[1].split("```", 1)[0].strip()
        try:
            parsed = json.loads(text)
            return parsed if isinstance(parsed, dict) else None
        except json.JSONDecodeError:
            logger.warning("Failed to parse JSON from LLM output")
            return None
