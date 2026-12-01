-- The log lines behind bug 1, for one failed run (question q08 in batch phase1). Each row is one wait
-- after a refusal: which log line it is (seq), how long the run waited, and which other runs had a model
-- call accepted by the provider during that wait (question id and log line of that call).
SELECT r.run || '.jsonl'                                AS log_file,
       r.seq                                            AS retry_seq,
       r.attempt,
       round(r.wait_ms / 1000.0, 1)                     AS waited_s,
       count(m.run)                                     AS sibling_calls_accepted,
       coalesce(string_agg(m.id || ' seq ' || CAST(m.seq AS VARCHAR), ', '), '')  AS which
FROM retries r
LEFT JOIN model_calls m
       ON m.batch = r.batch AND m.run <> r.run
      AND m.at_ms - m.latency_ms >= r.at_ms AND m.at_ms - m.latency_ms <= r.at_ms + r.wait_ms
WHERE r.batch = 'phase1' AND r.id = 'q08' AND r.status = '429'
GROUP BY r.run, r.seq, r.attempt, r.wait_ms
ORDER BY r.seq
