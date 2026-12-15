import concurrent.futures
import os
import re
import time
from typing import Callable, Dict, List, Optional, Type, TypeVar

from dotenv import load_dotenv
from google import genai
from google.genai import types
from PIL import Image
from pydantic import BaseModel

from purplerock.drivers.ai_studio_gui import ask_ai_studio_gui

T = TypeVar("T", bound=BaseModel)


class LLMRouter:
    def __init__(
        self,
        tiers: Optional[Dict[str, List[str]]] = None,
        models: Optional[List[str]] = None,
        temperature: float = 0.3,
        cooldown_sec: int = 90,
    ):
        load_dotenv()
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise ValueError("Missing GEMINI_API_KEY in .env file.")
        self.client = genai.Client(api_key=api_key)
        self.temperature = temperature
        self.cooldown_sec = cooldown_sec
        self._cooldowns: Dict[str, float] = {}
        self._disabled: set[str] = set()

        fallback = models or ["gemini-3.5-flash-lite", "gemini-3.5-flash"]
        self.tiers: Dict[str, List[str]] = tiers or {"default": fallback}
        if "default" not in self.tiers:
            first_list = next(iter(self.tiers.values()), fallback)
            self.tiers["default"] = first_list

    def _get_models_for_tier(self, tier: str) -> List[str]:
        candidates = self.tiers.get(tier) or self.tiers["default"]
        now = time.time()
        active = [
            m for m in candidates
            if m not in self._disabled and self._cooldowns.get(m, 0.0) <= now
        ]
        # If every model in tier is currently cooling down, try them all anyway
        return active if active else [m for m in candidates if m not in self._disabled]

    def _call_with_fallback(
        self,
        api_fn: Callable[[str], str],
        system_prompt: str,
        user_prompt: str,
        tier: str = "default",
        timeout_sec: int = 60,
    ) -> str:
        last_err: Optional[Exception] = None
        candidates = self._get_models_for_tier(tier)

        for model_name in candidates:
            for attempt in range(2):
                print(f"    [LLMRouter:{tier}] Calling {model_name} (attempt {attempt + 1})...", flush=True)
                pool = concurrent.futures.ThreadPoolExecutor(max_workers=1)
                future = pool.submit(api_fn, model_name)
                try:
                    result = future.result(timeout=timeout_sec)
                    pool.shutdown(wait=False)
                    return result
                except concurrent.futures.TimeoutError as exc:
                    pool.shutdown(wait=False, cancel_futures=True)
                    last_err = exc
                    print(f"    [LLMRouter:{tier}] {model_name} timed out ({timeout_sec}s). Failing over...", flush=True)
                    break
                except Exception as exc:
                    pool.shutdown(wait=False)
                    last_err = exc
                    msg = str(exc)
                    is_transient = "503" in msg or "UNAVAILABLE" in msg
                    is_quota = "429" in msg or "RESOURCE_EXHAUSTED" in msg
                    is_missing = "404" in msg or "NOT_FOUND" in msg

                    if is_transient and attempt == 0:
                        print(f"    [LLMRouter:{tier}] {model_name} busy (503). Retrying in 2s...", flush=True)
                        time.sleep(2)
                        continue
                    if is_quota:
                        self._cooldowns[model_name] = time.time() + self.cooldown_sec
                        print(f"    [LLMRouter:{tier}] {model_name} quota-limited (cooldown {self.cooldown_sec}s). Failing over...", flush=True)
                        break
                    if is_missing:
                        self._disabled.add(model_name)
                        print(f"    [LLMRouter:{tier}] {model_name} unavailable (404). Disabling for run.", flush=True)
                        break
                    if is_transient:
                        print(f"    [LLMRouter:{tier}] {model_name} still busy (503). Failing over...", flush=True)
                        break
                    raise

        print(f"[LLMRouter:{tier}] All API models exhausted. Falling back to GUI driver...")
        try:
            return ask_ai_studio_gui(system_prompt, user_prompt)
        except NotImplementedError:
            raise RuntimeError(f"All models failed for tier '{tier}'. Last error: {last_err}")

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: Type[T],
        images: Optional[List[str]] = None,
        tier: str = "default",
    ) -> T:
        def _run(model_name: str) -> str:
            contents: list = [user_prompt]
            if images:
                for img_path in images:
                    with Image.open(img_path) as im:
                        contents.append(im.copy())
            response = self.client.models.generate_content(
                model=model_name,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    response_mime_type="application/json",
                    response_schema=schema,
                    temperature=self.temperature,
                ),
            )
            return response.text or ""

        raw = self._call_with_fallback(_run, system_prompt, user_prompt, tier=tier)
        cleaned = self.extract_json_block(raw)
        return schema.model_validate_json(cleaned)

    def generate_text(
        self,
        system_prompt: str,
        user_prompt: str,
        images: Optional[List[str]] = None,
        tier: str = "default",
    ) -> str:
        def _run(model_name: str) -> str:
            contents: list = [user_prompt]
            if images:
                for img_path in images:
                    with Image.open(img_path) as im:
                        contents.append(im.copy())
            response = self.client.models.generate_content(
                model=model_name,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    temperature=self.temperature,
                ),
            )
            return response.text or ""

        return self._call_with_fallback(_run, system_prompt, user_prompt, tier=tier)

    @staticmethod
    def extract_python_code(text: str) -> str:
        match = re.search(r"```(?:python)?\s*(.*?)```", text, re.DOTALL | re.IGNORECASE)
        if match:
            return match.group(1).strip()
        return text.strip()

    @staticmethod
    def extract_json_block(text: str) -> str:
        match = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL | re.IGNORECASE)
        if match:
            return match.group(1).strip()
        return text.strip()