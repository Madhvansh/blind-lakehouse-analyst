-- Every batch on one line: how many questions reached the outcome, and what the batch cost.
SELECT batch,
       count(*)                                                                    AS questions,
       sum(CASE WHEN verdict IN ('correct', 'correct_refusal') THEN 1 ELSE 0 END)  AS reached,
       sum(CASE WHEN verdict = 'wrong' THEN 1 ELSE 0 END)                          AS wrong,
       sum(CASE WHEN verdict = 'needless_refusal' THEN 1 ELSE 0 END)               AS needless_refusal,
       sum(CASE WHEN verdict = 'answered_unanswerable' THEN 1 ELSE 0 END)          AS answered_unanswerable,
       sum(CASE WHEN verdict = 'failed' THEN 1 ELSE 0 END)                         AS failed,
       sum(model_calls)                                                            AS model_calls,
       sum(input_tokens)                                                           AS tokens_in,
       sum(output_tokens)                                                          AS tokens_out,
       round(sum(total_ms) / 1000.0)                                               AS run_seconds
FROM runs
WHERE verdict IS NOT NULL
GROUP BY batch
ORDER BY batch
