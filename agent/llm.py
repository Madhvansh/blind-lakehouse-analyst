"""The one place where anything is sent to a model.

Every request is built from labelled parts. Each part says where its text came from:
  static     a prompt file in this repository
  user       the question as typed
  catalog    table names, column names, types and counts
  model      the model's own earlier output, passed forward
  validator  a complaint written by code after a check failed
The full request and the reply go into the run log, so "what did the model see" is answered by the log.
"""
import hashlib
import itertools
import json
import os
import random
import re
import threading
import time

import httpx
from dotenv import load_dotenv

from . import config

load_dotenv(os.environ.get("AGENT_ENV_FILE") or config.ROOT / ".env")  # keys live in .env, never in the repository
SPEND_FILE = config.ROOT / ".spend.json"
_spend_lock = threading.Lock()


class Diverged(Exception):
    """A replay asked for a model call that is not in the recording."""


def request_hash(model: str, parts: list) -> str:
    body = json.dumps([model, [[p["role"], p["text"]] for p in parts]])
    return hashlib.sha256(body.encode()).hexdigest()[:16]


def parse_json(text: str):
    """The reply should be one JSON object. Accept it with or without text around it."""
    match = re.search(r"\{.*\}", text or "", re.S)
    try:
        return json.loads(match.group(0)) if match else None
    except json.JSONDecodeError:
        return None


def _add_spend(usd: float) -> None:
    """Paid calls only. Stops the process once the cap in PAID_CAP_USD (default 3) is reached."""
    with _spend_lock:
        total = json.loads(SPEND_FILE.read_text())["usd"] if SPEND_FILE.exists() else 0.0
        total += usd
        SPEND_FILE.write_text(json.dumps({"usd": round(total, 6)}))
    if total >= float(os.environ.get("PAID_CAP_USD", "3")):
        raise RuntimeError(f"paid model budget reached: {total:.2f} USD")


class LLM:
    def __init__(self, provider: str = "groq", model: str = None, recording: dict = None, extra: dict = None):
        settings = config.PROVIDERS[provider]
        self.provider, self.url, self.key_env = provider, settings["url"], settings["key_env"]
        self.model = model or settings["model"]
        self.recording = recording  # {request_hash: logged model_call} when replaying, else None
        self.extra = extra or {}
        keys = [v for k, v in sorted(os.environ.items()) if k.startswith(self.key_env) and v]
        keys = keys[:int(os.environ.get("MAX_KEYS", len(keys) or 1))]  # MAX_KEYS=1: behave like one free account
        self.n_keys = len(keys)
        self._keys = itertools.cycle(keys) if keys else None
        self._lock = threading.Lock()
        self._client = httpx.Client(timeout=120)

    def chat(self, log, step: str, parts: list) -> str:
        """Send one request, write it and the reply to the run log, return the reply text."""
        digest = request_hash(self.model, parts)
        if self.recording is not None:
            old = self.recording.get(digest)
            if old is None:
                log.event("diverged", step=step, request_hash=digest, request=parts)
                raise Diverged(step)
            log.event("model_call", step=step, provider=old["provider"], model=old["model"], request=parts,
                      request_hash=digest, response=old["response"], input_tokens=old["input_tokens"],
                      output_tokens=old["output_tokens"], reasoning_tokens=old.get("reasoning_tokens", 0),
                      latency_ms=old["latency_ms"], attempts=old["attempts"], replayed=True)
            return old["response"]
        if self._keys is None:
            raise RuntimeError(f"no API key found: put {self.key_env}=... in .env")
        body = {"model": self.model, "temperature": 0, "response_format": {"type": "json_object"},
                "messages": [{"role": p["role"], "content": p["text"]} for p in parts], **self.extra}
        for attempt in range(1, config.MODEL_ATTEMPTS + 1):
            with self._lock:
                key = next(self._keys)
            started = time.perf_counter()
            try:
                reply = self._client.post(self.url, headers={"Authorization": f"Bearer {key}"}, json=body)
                status = reply.status_code
            except httpx.HTTPError as error:
                reply, status = None, type(error).__name__
            latency = round((time.perf_counter() - started) * 1000)
            if status == 200:
                data = reply.json()
                usage = data.get("usage") or {}
                text = data["choices"][0]["message"].get("content") or ""
                details = usage.get("completion_tokens_details") or {}
                log.event("model_call", step=step, provider=self.provider, model=self.model, request=parts,
                          request_hash=digest, response=text, input_tokens=usage.get("prompt_tokens", 0),
                          output_tokens=usage.get("completion_tokens", 0),
                          reasoning_tokens=details.get("reasoning_tokens", 0), latency_ms=latency,
                          attempts=attempt, replayed=False, cost_usd=usage.get("cost"))
                if usage.get("cost"):
                    _add_spend(float(usage["cost"]))
                return text
            detail = reply.text[:300] if reply is not None else ""
            if attempt == config.MODEL_ATTEMPTS or status in (401, 403, 404, 413):
                log.event("model_error", step=step, status=status, attempt=attempt, detail=detail)
                raise RuntimeError(f"model call failed with status {status}: {detail[:120]}")
            retry_after = float(reply.headers.get("retry-after", 0) or 0) if reply is not None else 0.0
            # Wait as long as the provider asks; otherwise back off with jitter so parallel runs do not retry together.
            wait = retry_after + random.random() if retry_after else random.uniform(0.5, min(30.0, 2.0 ** attempt))
            if status == 429 and attempt < self.n_keys:
                wait = 0.5  # another key is available: switch to it instead of waiting
            log.event("model_retry", step=step, status=status, attempt=attempt, wait_ms=round(wait * 1000),
                      detail=detail[:160])
            time.sleep(wait)
