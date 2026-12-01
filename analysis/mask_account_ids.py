"""One-off: mask the provider's organization id in logs written before the logger masked it itself.

    python -m analysis.mask_account_ids

Phase 1 and early Phase 2 logs quote the provider's error text, which contains the account's organization id
(org_...). It identifies an account; it is not a credential. The logger now masks it when writing
(agent/llm.py). This script applies the same mask to the older committed logs. Nothing else is changed.
"""
import re

from agent import config


def main() -> None:
    changed = 0
    for path in config.RUNS.rglob("*.jsonl"):
        text = path.read_text(encoding="utf-8")
        masked = re.sub(r"org_[A-Za-z0-9]{8,}", "org_<masked>", text)
        if masked != text:
            path.write_text(masked, encoding="utf-8", newline="\n")
            changed += 1
    print(f"masked organization ids in {changed} log files")


if __name__ == "__main__":
    main()
