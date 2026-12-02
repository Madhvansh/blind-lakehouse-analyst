"""The one place where anything is sent to a model.

Every request is built from labelled parts. Each part says where its text came from:
  static     a prompt file in this repository
  user       the question as typed
  catalog    table names, column names, types and counts
  context    the context layer: the same names and counts, where columns point, and reviewed sentences on
             what tables and columns mean (agent/context.py). Never a stored value
  model      the model's own earlier output, passed forward
  validator  a complaint written by code after a check failed
The full request and the reply go into the run log, so "what did the model see" is answered by the log.
"""
import collections
import hashlib
import itertools
import json
import os
import random
import re
import threading
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv

from . import config

load_dotenv(os.environ.get("AGENT_ENV_FILE") or config.ROOT / ".env")  # keys live in .env, never in the repository


def spend_dir(root: Path = config.ROOT) -> Path:
    """Where paid calls are counted: one folder for every checkout of this repository on this machine.

    Until the third round the ledger lived inside the checkout (`<root>/.spend`). On 3 Dec I measured in two
    checkouts at once. Each counted only its own spend, each stayed under the cap, and together they went
    0.27 USD over it: what OpenRouter reported and what my ledgers summed to differed by one whole folder.
    A cap has to be shared by everything that spends. `root` is not used any more; it is the argument
    the old rule depended on, kept so the test can show the place does not move with the checkout."""
    return Path(os.environ.get("AGENT_SPEND_DIR") or Path.home() / ".blind-lakehouse-analyst" / "spend")


SPEND_DIR = spend_dir()  # paid calls: one file per process, one folder per machine
_LEDGER = f"{os.getpid()}-{random.randrange(16 ** 8):08x}.log"                # this process's own file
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


def spent() -> float:
    """What paid calls have cost so far in this folder: the sum of every line of every process's ledger."""
    total = 0.0
    for ledger in SPEND_DIR.glob("*.log") if SPEND_DIR.exists() else []:
        for line in ledger.read_text(encoding="utf-8", errors="ignore").splitlines():
            try:
                total += float(line)
            except ValueError:  # a line that cannot be read is skipped, never fatal
                pass
    old = config.ROOT / ".spend.json"  # the first version's file: read what it holds, even if it is damaged
    if old.exists():
        number = re.search(r"\d+\.\d+|\d+", old.read_text(encoding="utf-8", errors="ignore"))
        total += float(number.group(0)) if number else 0.0
    return total


def _add_spend(usd: float) -> None:
    """Paid calls only. Stops the process once the cap in PAID_CAP_USD (default 3) is reached.

    Each process appends to a ledger file of its own, and the total is the sum over all of them.
    The first version kept one JSON total in one file and rewrote it on every call, under a lock that only
    threads share. Two batches started in the same folder are two processes. On 2 Dec they rewrote the file in
    the same instant and left `{"usd": 0.47455}}` behind; every later model call in both batches died reading
    it (runs/ledger_fault_r2: 30 of 30 runs ended with JSONDecodeError).
    My first fix, one shared file that every process appends to, failed its own test: four processes, 600
    appends, 555 lines arrived. What must not be shared is now not shared."""
    with _spend_lock:
        SPEND_DIR.mkdir(parents=True, exist_ok=True)
        with open(SPEND_DIR / _LEDGER, "a", encoding="utf-8") as ledger:
            ledger.write(f"{usd:.6f}\n")
        total = spent()
    if total >= float(os.environ.get("PAID_CAP_USD", "3")):
        raise RuntimeError(f"paid model budget reached: {total:.2f} USD")


class Budget:
    """A local copy of one API key's tokens-per-minute allowance, shared by every thread that uses the key.

    Why it exists: in Phase 1 each run retried on its own. After a refusal (HTTP 429) a run waited as long as
    the provider asked, but in 94 of 135 such waits another run was let in meanwhile and spent the refilled
    tokens, so the waiting run was refused again; after six tries it failed (14 of 36 runs).
    Now a request must reserve its tokens here before it is sent, so two runs can never spend the same refill.
    The provider's bucket refills continuously, so this one does too.
    """

    def __init__(self, per_minute: float):
        self.capacity = self.level = float(per_minute)
        self.stamp = time.monotonic()
        self.lock = threading.Lock()

    def _refill(self) -> float:
        now = time.monotonic()
        self.level = min(self.capacity, self.level + (now - self.stamp) * self.capacity / 60.0)
        self.stamp = now
        return now

    def reserve(self, need: float) -> float:
        """Take `need` tokens and return 0, or take nothing and return the seconds to wait."""
        with self.lock:
            self._refill()
            need = min(need, self.capacity)
            if self.level >= need:
                self.level -= need
                return 0.0
            return (need - self.level) * 60.0 / self.capacity

    def learn(self, headers, unused: float = 0.0) -> None:
        """After a reply: give back what the call reserved but did not use, take the real limit from the
        provider, and never believe we have more than the provider reports."""
        with self.lock:
            self._refill()
            self.level = min(self.capacity, self.level + max(0.0, unused))
            if headers.get("x-ratelimit-limit-tokens"):
                self.capacity = float(headers["x-ratelimit-limit-tokens"])
            if headers.get("x-ratelimit-remaining-tokens"):
                self.level = min(self.level, float(headers["x-ratelimit-remaining-tokens"]))

    def refused(self, retry_after: float, need: float) -> None:
        """After a 429 the provider says when this request will fit. Set the shared level to match, so every
        thread sees the same shortage and the refused request is not overtaken by a sibling."""
        with self.lock:
            self._refill()
            self.level = min(self.level, max(0.0, min(need, self.capacity) - retry_after * self.capacity / 60.0))


class LLM:
    def __init__(self, provider: str = "groq", model: str = None, recording: dict = None, extra: dict = None):
        settings = config.PROVIDERS[provider]
        self.provider, self.url, self.key_env = provider, settings["url"], settings["key_env"]
        self.model = model or settings["model"]
        self.recording = recording  # {request_hash: logged model_call} when replaying, else None
        self.extra = extra if extra is not None else settings.get("extra", {})
        keys = [v for k, v in sorted(os.environ.items()) if k.startswith(self.key_env) and v]
        keys = keys[int(os.environ.get("SKIP_KEYS", 0)):]
        keys = keys[:int(os.environ.get("MAX_KEYS", len(keys) or 1))]  # MAX_KEYS=1: behave like one free account
        self._keys = keys
        # One budget per key, only for providers that limit tokens per minute. The starting value is a
        # guess; the headers of the first reply correct it.
        per_minute = settings.get("tokens_per_minute")
        self._budgets = [Budget(per_minute) for _ in keys] if per_minute else None
        self._turn = itertools.count()
        self._line, self._line_lock = collections.deque(), threading.Lock()  # requests waiting, oldest first
        self._client = httpx.Client(timeout=120)

    def _admit(self, log, step: str, need: float) -> int:
        """Pick a key and, where the provider limits tokens per minute, wait for room in that key's budget.

        Requests are let in in the order they arrived. Until the third round any request that fitted was let
        in at once. The log of runs/set2_check_r1 (s12) showed what that does to a large request: 4,989
        tokens on a key that refills 8,000 a minute waited through eight refills, 3.5 minutes, while the
        other worker's smaller requests took each refill first. It is the Phase 1 failure in a milder form:
        nothing crashed, but a request could be overtaken for as long as smaller ones kept coming."""
        if self._budgets is None:
            return next(self._turn) % len(self._keys)
        ticket, queued_at = object(), time.perf_counter()
        with self._line_lock:
            self._line.append(ticket)
            behind = len(self._line) - 1
        try:
            while True:
                with self._line_lock:
                    my_turn = self._line[0] is ticket
                if not my_turn:  # someone asked before this request: they go first
                    time.sleep(0.05)
                    continue
                if behind:  # the time spent in line is logged once, when this request reaches the front
                    log.event("budget_wait", step=step, wait_ms=round((time.perf_counter() - queued_at) * 1000),
                              need_tokens=round(need), in_line_behind=behind)
                    behind = 0
                first = next(self._turn) % len(self._keys)
                waits = []
                for key in [first] + [k for k in range(len(self._keys)) if k != first]:  # the key in turn, then any
                    wait = self._budgets[key].reserve(need)
                    if wait == 0.0:
                        return key
                    waits.append(wait)
                wait = min(waits) + random.uniform(0.05, 0.25)  # jitter: sleepers do not all wake in one instant
                log.event("budget_wait", step=step, wait_ms=round(wait * 1000), need_tokens=round(need))
                time.sleep(wait)
        finally:
            with self._line_lock:
                self._line.remove(ticket)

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
        if not self._keys:
            raise RuntimeError(f"no API key found: put {self.key_env}=... in .env")
        # What the provider will charge against the minute, measured in the Phase 1 logs: its "Requested N"
        # figure was the input (2.8 characters per token) plus about 800 tokens kept back for the reply.
        need = sum(len(p["text"]) for p in parts) / 2.8 + 800
        body = {"model": self.model, "temperature": 0, "response_format": {"type": "json_object"},
                "messages": [{"role": p["role"], "content": p["text"]} for p in parts], **self.extra}
        for attempt in range(1, config.MODEL_ATTEMPTS + 1):
            slot = self._admit(log, step, need)
            started = time.perf_counter()
            try:
                reply = self._client.post(self.url, headers={"Authorization": f"Bearer {self._keys[slot]}"}, json=body)
                status = reply.status_code
            except httpx.HTTPError as error:
                reply, status = None, type(error).__name__
            latency = round((time.perf_counter() - started) * 1000)
            if self._budgets is not None and reply is not None:
                used = (reply.json().get("usage") or {}).get("total_tokens", need) if status == 200 else need
                self._budgets[slot].learn(reply.headers, unused=need - used)
            if status == 200:
                data = reply.json()
                usage = data.get("usage") or {}
                text = data["choices"][0]["message"].get("content") or ""
                details = usage.get("completion_tokens_details") or {}
                log.event("model_call", step=step, provider=self.provider, model=self.model, request=parts,
                          request_hash=digest, response=text, input_tokens=usage.get("prompt_tokens", 0),
                          output_tokens=usage.get("completion_tokens", 0),
                          reasoning_tokens=details.get("reasoning_tokens", 0), latency_ms=latency,
                          attempts=attempt, replayed=False, cost_usd=usage.get("cost"),
                          cached_tokens=(usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0))
                if usage.get("cost"):
                    _add_spend(float(usage["cost"]))
                return text
            # The provider's error text names the account's organization id. That is not for the log.
            detail = re.sub(r"org_[A-Za-z0-9]+", "org_<masked>", reply.text[:300]) if reply is not None else ""
            if attempt == config.MODEL_ATTEMPTS or status in (401, 403, 404, 413):
                log.event("model_error", step=step, status=status, attempt=attempt, detail=detail, request=parts)
                raise RuntimeError(f"model call failed with status {status}: {detail[:120]}")
            retry_after = float(reply.headers.get("retry-after", 0) or 0) if reply is not None else 0.0
            if status == 429 and self._budgets is not None:
                # Tell every thread on this key, not only this one. The waiting itself happens in _admit.
                self._budgets[slot].refused(retry_after or 5.0, need)
                wait = 0.0
            else:  # other errors: back off with jitter so parallel runs do not retry together
                wait = retry_after + random.random() if retry_after else random.uniform(0.5, min(30.0, 2.0 ** attempt))
            log.event("model_retry", step=step, status=status, attempt=attempt, wait_ms=round(wait * 1000),
                      retry_after_s=retry_after, detail=detail[:300])  # the provider's own hint is logged too
            time.sleep(wait)
