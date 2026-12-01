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


def test_never_believes_more_than_the_provider_reports():
    budget = Budget(6000)
    budget.learn({"x-ratelimit-limit-tokens": "8000", "x-ratelimit-remaining-tokens": "500"})
    assert budget.capacity == 8000
    assert budget.reserve(400) == 0.0
    assert budget.reserve(400) > 0  # only about 100 left of the 500 the provider reported
