-- Wall-clock time of a batch against the provider's own floor. The free tier allows 8,000 tokens a minute and
-- starts with a full minute's allowance, so a batch that uses T tokens cannot finish in less than
-- (T - 8000) / 8000 minutes however the requests are ordered.
WITH span AS (
    SELECT batch, min(at_ms - latency_ms) AS first_ms, max(at_ms) AS last_ms,
           sum(input_tokens + output_tokens) AS tokens, count(*) AS model_calls
    FROM model_calls
    GROUP BY batch
),
waits AS (SELECT batch, count(*) AS refusals_429 FROM retries WHERE status = '429' GROUP BY batch)
SELECT span.batch,
       span.model_calls,
       span.tokens,
       coalesce(waits.refusals_429, 0)                            AS refusals_429,
       round((span.last_ms - span.first_ms) / 60000.0, 1)          AS wall_minutes,
       round(greatest(span.tokens - 8000, 0) / 8000.0, 1)          AS provider_floor_minutes
FROM span
LEFT JOIN waits ON waits.batch = span.batch
ORDER BY span.batch
