"""Quick manual test for the Gemini wrapper.

Run from the backend folder:
    python check_gemini.py mock     -> tests mock mode
    python check_gemini.py real     -> one real call
    python check_gemini.py retry    -> forces a validation failure (2 attempts)
    python check_gemini.py parallel -> 4 real calls, only 2 run at once
"""

import asyncio
import sys

from app.core.config import settings
from app.core.logging_config import setup_logging
from app.services.gemini_service import GeminiError, generate_json

PROMPT = 'Return ONLY this JSON: {"message": "hello"}'


async def main(mode: str) -> None:
    setup_logging()
    print("dev_mock_gemini =", settings.dev_mock_gemini)

    try:
        if mode == "parallel":
            calls = [
                generate_json(PROMPT, task=f"ping{i}", required_keys=["message"])
                for i in range(4)
            ]
            results = await asyncio.gather(*calls)
            print(results)
        elif mode == "retry":
            # "nope" is never in the answer, so validation fails twice
            result = await generate_json(PROMPT, task="ping", required_keys=["nope"])
            print(result)
        else:
            result = await generate_json(PROMPT, task="ping", required_keys=["message"])
            print(result)
    except GeminiError as e:
        print("GeminiError:", e)


asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "mock"))