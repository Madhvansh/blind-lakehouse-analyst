"""The shared token budget: the fix for the Phase 1 bug where parallel runs spent each other's refill."""
import threading

from agent.llm import Budget


def test_tokens_are_spent_once():
    budget = Budget(6000)
    assert budget.reserve(3000) == 0.0
    assert budget.reserve(3000) == 0.0
    wait = budget.reserve(3000)  # the bucket is empty: 3000 tokens refill in 30 seconds
    assert 29 < wait <= 30


def test_parallel_threads_cannot_spend_the_same_tokens():
    budget = Budget(400)
    granted, barrier = [], threading.Barrier(8)

    def worker():
        barrier.wait()  # all eight ask at the same instant
        granted.append(budget.reserve(100) == 0.0)

    threads = [threading.Thread(target=worker) for _ in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sum(granted) == 4  # 400 tokens, 100 each: exactly four are let through, never five


def test_a_refusal_makes_every_thread_wait_as_long_as_the_provider_says():
    budget = Budget(6000)
    budget.refused(retry_after=12.5, need=3000)  # the provider: "these 3000 tokens will fit in 12.5 seconds"
    wait = budget.reserve(3000)
    assert 12 < wait <= 12.5


def test_unused_tokens_are_given_back():
    budget = Budget(6000)
    assert budget.reserve(3000) == 0.0
    budget.learn({}, unused=1000)  # the call reserved 3000 and used 2000
    assert budget.reserve(4000) == 0.0


def test_two_processes_can_write_the_spend_ledger_at_once(tmp_path):
    """Found on 2 Dec: two batches started in one folder rewrote the old one-number ledger in the same instant,
    left `{"usd": 0.47455}}` behind, and every later run in both batches died reading it
    (runs/ledger_fault_r2: 30 of 30). Four processes, 150 paid calls each, all at once, in one folder.
    A first fix (one file, every process appends) failed this test: 555 of 600 lines arrived."""
    import os
    import subprocess
    import sys
    code = ("from agent import llm\n"
            "for _ in range(150):\n"
            "    llm._add_spend(0.001)\n")
    env = {**os.environ, "AGENT_SPEND_DIR": str(tmp_path), "PAID_CAP_USD": "1000"}
    workers = [subprocess.Popen([sys.executable, "-c", code], env=env) for _ in range(4)]
    assert [w.wait() for w in workers] == [0, 0, 0, 0]
    lines = [line for file in tmp_path.glob("*.log") for line in file.read_text(encoding="utf-8").splitlines()]
    assert len(list(tmp_path.glob("*.log"))) == 4 and len(lines) == 600 and set(lines) == {"0.001000"}


def test_a_damaged_ledger_line_is_skipped_not_fatal(tmp_path, monkeypatch):
    from agent import llm
    (tmp_path / "old.log").write_text('0.250000\n{"usd": 0.47455}}\n0.250000\n', encoding="utf-8")
    monkeypatch.setattr(llm, "SPEND_DIR", tmp_path)
    monkeypatch.setattr(llm.config, "ROOT", tmp_path)  # no ledger of the first kind next to it
    monkeypatch.setenv("PAID_CAP_USD", "1000")
    llm._add_spend(0.5)
    assert abs(llm.spent() - 1.0) < 1e-9  # the damaged line is skipped, the three good ones count


def test_the_spending_cap_is_shared_by_every_checkout(tmp_path, monkeypatch):
    """Two checkouts of this repository must count against one cap. With the ledger inside the checkout
    (the rule until round 3) each saw only its own spend, and the cap was overspent by 0.27 USD."""
    from agent import llm
    monkeypatch.delenv("AGENT_SPEND_DIR", raising=False)
    first, second = llm.spend_dir(tmp_path / "checkout_a"), llm.spend_dir(tmp_path / "checkout_b")
    assert first == second and tmp_path not in first.parents


def test_a_large_request_is_not_overtaken_by_a_small_one_that_came_later():
    """runs/set2_check_r1, s12: a request of 4,989 tokens waited 3.5 minutes on a key that refills 8,000 a
    minute, because the other worker's smaller requests were let in first every time. Here the key refills
    1,000 tokens a second and is empty. A request for 900 arrives, then one for 100. Let in by size, the small
    one would go first after 0.1 seconds. Let in by arrival, the large one goes first."""
    import collections
    import itertools
    import threading
    import time

    from agent.llm import LLM

    class Log:
        def event(self, *args, **fields):
            pass

    llm = LLM.__new__(LLM)
    llm._keys, llm._turn = ["one key"], itertools.count()
    llm._line, llm._line_lock = collections.deque(), threading.Lock()
    llm._budgets = [Budget(60_000)]
    llm._budgets[0].level = 0.0
    order = []

    def ask(name, need):
        llm._admit(Log(), "test", need)
        order.append(name)

    large = threading.Thread(target=ask, args=("large", 900))
    small = threading.Thread(target=ask, args=("small", 100))
    large.start()
    time.sleep(0.03)
    small.start()
    large.join(5)
    small.join(5)
    assert order == ["large", "small"]


def test_never_believes_more_than_the_provider_reports():
    budget = Budget(6000)
    budget.learn({"x-ratelimit-limit-tokens": "8000", "x-ratelimit-remaining-tokens": "500"})
    assert budget.capacity == 8000
    assert budget.reserve(400) == 0.0
    assert budget.reserve(400) > 0  # only about 100 left of the 500 the provider reported
