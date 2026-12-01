-- Hypothesis 1 for the failed runs: "my retry ignores how long the provider says to wait".
-- Without the provider's hint, the code waits at most 2 seconds before a first retry (see llm.py).
-- If first-retry waits are longer than 2 seconds, the hint was read and obeyed, and the hypothesis is dead.
SELECT batch,
       count(*)                            AS first_retries,
       round(min(wait_ms) / 1000.0, 1)     AS shortest_wait_s,
       round(avg(wait_ms) / 1000.0, 1)     AS average_wait_s,
       round(max(wait_ms) / 1000.0, 1)     AS longest_wait_s,
       sum(CASE WHEN wait_ms <= 2000 THEN 1 ELSE 0 END) AS waits_of_2s_or_less
FROM retries
WHERE status = '429' AND attempt = 1
GROUP BY batch
ORDER BY batch
