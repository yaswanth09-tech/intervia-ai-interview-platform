"""
Thin wrapper around the Gemini API's generateContent REST endpoint.

Uses plain httpx rather than the SDK to keep the dependency footprint small.

Rules this file enforces:
- low temperature, JSON only
- validate the JSON (must be an object, must have required keys)
- retry once on failure
- at most N calls at the same time (free-tier limit)
- DEV_MOCK_GEMINI=true returns saved JSON from app/mock_data/<task>.json
"""

import asyncio
import json
import logging
import time
from pathlib import Path

import httpx

from app.core.config import settings

logger = logging.getLogger("intervia.gemini")

GEMINI_ENDPOINT_TEMPLATE = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
)

# Folder with saved answers for mock mode: backend/app/mock_data
MOCK_DIR = Path(__file__).resolve().parents[1] / "mock_data"

# Only N Gemini calls may run at the same time
_semaphore = asyncio.Semaphore(settings.gemini_max_parallel)


class GeminiError(Exception):
    pass


def check_json(data, required_keys: list[str] | None) -> dict:
    """Make sure the result is an object and has every required key."""
    if not isinstance(data, dict):
        raise GeminiError("Gemini JSON must be an object, not a list or text.")
    for key in required_keys or []:
        if key not in data:
            raise GeminiError(f"Gemini JSON is missing the key '{key}'.")
    return data


def load_mock(task: str) -> dict:
    """Read the saved JSON for this task name."""
    path = MOCK_DIR / f"{task}.json"
    if not path.exists():
        raise GeminiError(f"Mock file not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


async def _call_gemini_once(prompt: str, temperature: float, timeout: float) -> dict:
    """One real HTTP call to Gemini. Returns the parsed JSON."""
    url = GEMINI_ENDPOINT_TEMPLATE.format(model=settings.gemini_model)

    payload = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "response_mime_type": "application/json",
            "temperature": temperature,
        },
    }

    async with httpx.AsyncClient(timeout=timeout) as client:
        try:
            response = await client.post(
                url,
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": settings.gemini_api_key,
                },
                json=payload,
            )
        except httpx.RequestError as e:
            raise GeminiError(f"Could not reach Gemini API: {e}") from e

    if response.status_code != 200:
        raise GeminiError(f"Gemini API returned {response.status_code}: {response.text[:300]}")

    data = response.json()
    try:
        text = data["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError) as e:
        raise GeminiError(f"Unexpected Gemini response shape: {data}") from e

    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        raise GeminiError(f"Gemini did not return valid JSON: {text[:300]}") from e


async def generate_json(
    prompt: str,
    timeout: float = 60.0,
    *,
    task: str = "generic",
    required_keys: list[str] | None = None,
    temperature: float | None = None,
) -> dict:
    """Get validated JSON from Gemini (or from a mock file in dev mode).

    task          : short name, e.g. "ping". Used for the mock file name and logs.
    required_keys : top-level keys the JSON must contain.
    temperature   : leave empty to use the low default from settings.

    Raises GeminiError if both attempts fail.
    """
    # Mock mode: no network, no API key needed
    if settings.dev_mock_gemini:
        data = check_json(load_mock(task), required_keys)
        logger.info("task=%s MOCK used (no Gemini call)", task)
        return data

    if not settings.gemini_api_key:
        raise GeminiError("GEMINI_API_KEY is not configured on the backend.")

    temp = settings.gemini_temperature if temperature is None else temperature
    last_error = None

    for attempt in (1, 2):  # first try + one retry
        started = time.time()
        try:
            async with _semaphore:  # wait here if too many calls are running
                data = await _call_gemini_once(prompt, temp, timeout)
            data = check_json(data, required_keys)
            logger.info(
                "task=%s attempt=%d OK in %.1fs", task, attempt, time.time() - started
            )
            return data
        except GeminiError as e:
            last_error = e
            logger.warning("task=%s attempt=%d FAILED: %s", task, attempt, e)
            if attempt == 1:
                await asyncio.sleep(1)  # short pause before the retry

    raise GeminiError(f"Gemini failed after 2 attempts: {last_error}")