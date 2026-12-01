-- Hypothesis 3 for the failed runs: "while one run waits, the other parallel runs spend the tokens it is
-- waiting for". For every wait after a 429, count the model calls of OTHER runs that the provider
-- accepted during that wait (a call is accepted at at_ms - latency_ms).
WITH waits AS (
    SELECT batch, run, seq, at_ms AS wait_from, at_ms + wait_ms AS wait_to
    FROM retries
    WHERE status = '429'
),
hits AS (
    SELECT w.batch, w.run, w.seq, count(m.run) AS sibling_calls_accepted
    FROM waits w
    LEFT JOIN model_calls m
           ON m.batch = w.batch AND m.run <> w.run
          AND m.at_ms - m.latency_ms >= w.wait_from AND m.at_ms - m.latency_ms <= w.wait_to
    GROUP BY w.batch, w.run, w.seq
)
SELECT batch,
       count(*)                                                     AS waits,
       sum(CASE WHEN sibling_calls_accepted > 0 THEN 1 ELSE 0 END)  AS waits_where_a_sibling_got_in,
       round(avg(sibling_calls_accepted), 2)                        AS sibling_calls_per_wait
FROM hits
GROUP BY batch
ORDER BY batch
