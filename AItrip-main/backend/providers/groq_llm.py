"""
Groq LLM Provider for AITrip.
Implements real LLM reasoning for LangGraph multi-agent system, itinerary synthesis,
conflict detection, and dynamic replanning using Groq Cloud fast inference.
"""

import os
import httpx
import logging
from typing import List, Dict, Any, Optional

from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)

def get_groq_key() -> str:
    return os.getenv("GROQ_API_KEY", "").strip()

# Standard production models supported on Groq Cloud
SUPPORTED_MODELS = [
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
    "qwen/qwen3.8-27b",
    "llama-3.3-70b-versatile",
    "llama-3.1-8b-instant",
]

class GroqLLMProvider:
    @classmethod
    async def chat_completion(
        cls,
        messages: List[Dict[str, str]],
        temperature: float = 0.3,
        max_tokens: int = 1500,
        preferred_model: Optional[str] = None,
    ) -> Optional[str]:
        api_key = get_groq_key()
        if not api_key:
            return None

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

        models_to_try = [preferred_model] if preferred_model else []
        for m in SUPPORTED_MODELS:
            if m not in models_to_try:
                models_to_try.append(m)

        for model in models_to_try:
            if not model:
                continue
            payload = {
                "model": model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
            }

            try:
                async with httpx.AsyncClient(timeout=20.0) as client:
                    resp = await client.post(
                        "https://api.groq.com/openai/v1/chat/completions",
                        headers=headers,
                        json=payload,
                    )
                    if resp.status_code == 200:
                        content = resp.json()["choices"][0]["message"]["content"]
                        logger.info(f"Groq LLM success with model {model}")
                        return content
                    else:
                        logger.debug(f"Groq model {model} returned {resp.status_code}: {resp.text[:80]}")
            except Exception as e:
                logger.warning(f"Groq request error on model {model}: {e}")

        return None
