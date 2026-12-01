-- One line per question: what happened. The starting point for reading the logs.
SELECT id, category, expect, outcome, verdict, row_count, model_calls, failed_checks, retries,
       total_ms, input_tokens + output_tokens AS tokens
FROM runs
WHERE verdict IS NOT NULL
ORDER BY batch, id
