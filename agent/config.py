"""Paths, limits, the outcome sentence and the model endpoints. Every other file imports from here."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Parquet files, built by `python -m agent setup`. AGENT_LAKE=lake_twin points every part of the agent at
# the renamed twin instead (an experiment, see evals/twin.py).
LAKE = ROOT / os.environ.get("AGENT_LAKE", "lake")
CATALOG = LAKE / "catalog.json"      # table names, column names, types and counts. No values.
RUNS = ROOT / "runs"                 # one .jsonl log per run
PROMPTS = Path(__file__).resolve().parent / "prompts"

OUTCOME = (
    "Given a plain-English question about a 24-table retail lakehouse, return the correct answer and the "
    "single read-only SQL query that produced it, or say the lakehouse cannot answer it, while the model is "
    "sent only the catalog (table names, column names, types and counts) and never a row or a query result."
)

# The sentence above was written before the first run and is what Phase 1 and the first round of Phase 2
# were built and measured against. The second round changed one part of it, on evidence from the logs and
# in the open. What may be sent got wider: the context layer, which is reviewed sentences plus facts about
# structure that were worked out from the data (which column points where, which share is empty, how many
# records describe how many things). What may never be sent is now said in full: a stored value is named,
# and the build refuses a context layer that contains one.
OUTCOME_WITH_CONTEXT = (
    "Given a plain-English question about a 24-table retail lakehouse, return the correct answer and the "
    "single read-only SQL query that produced it, or say the lakehouse cannot answer it, while the model is "
    "sent only the catalog and its context layer (names, types, counts, and reviewed sentences on what the "
    "tables and columns mean) and never a row, a stored value or a query result."
)

SCALE = 0.1              # TPC-DS scale factor: 24 tables, about 38 MB of Parquet
ROW_CAP = 1000           # rows of a result that are kept and shown
HARD_CAP = 200_000       # rows of a result that are read at all
QUERY_TIMEOUT_S = 20     # a query still running after this is killed
MAX_SQL_RETRIES = 2      # times the model may rewrite a query that failed a check
MODEL_ATTEMPTS = 6       # tries for one model call when the provider answers 429 or 5xx

PROVIDERS = {
    "groq": {
        "url": "https://api.groq.com/openai/v1/chat/completions",
        "key_env": "GROQ_API_KEY",
        "model": "openai/gpt-oss-120b",
        "tokens_per_minute": 6000,  # first guess for the free tier; replaced by the provider's own header
    },
    "openrouter": {
        "url": "https://openrouter.ai/api/v1/chat/completions",
        "key_env": "OPENROUTER_API_KEY",
        "model": "openai/gpt-oss-120b",
        # Same model on the same host as the free default, paid, so batches are not rate limited.
        "extra": {"provider": {"order": ["groq"], "allow_fallbacks": False}, "usage": {"include": True}},
    },
    "gemini": {
        "url": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        "key_env": "GEMINI_API_KEY",
        "model": "gemini-3.8-flash",
    },
}
