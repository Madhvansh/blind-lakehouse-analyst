-- The sealed set: 30 questions written with the second set, never read while the agent was changed, and run
-- only after the shipped code was tagged. Three runs per version.
SELECT CASE WHEN batch LIKE 'sealed_phase1%' THEN '1 phase 1'
            WHEN batch LIKE 'sealed_final%'  THEN '2 round 1 final'
            WHEN batch LIKE 'sealed_ctxoff%' THEN '3 the shipped code with the context layer off'
            WHEN batch LIKE 'sealed_round2%' THEN '4 round 2 (shipped)'
       END                                                                         AS version,
       count(DISTINCT batch)                                                       AS batches,
       count(*)                                                                    AS runs,
       sum(CASE WHEN verdict IN ('correct', 'correct_refusal') THEN 1 ELSE 0 END)  AS reached,
       sum(CASE WHEN verdict = 'wrong' THEN 1 ELSE 0 END)                          AS wrong,
       sum(CASE WHEN verdict = 'needless_refusal' THEN 1 ELSE 0 END)               AS needless_refusal,
       sum(CASE WHEN verdict = 'answered_unanswerable' THEN 1 ELSE 0 END)          AS answered_unanswerable,
       sum(CASE WHEN verdict = 'failed' THEN 1 ELSE 0 END)                         AS failed,
       round(avg(model_calls), 2)                                                  AS model_calls_per_question,
       round(avg(input_tokens))                                                    AS input_tokens_per_question
FROM runs
WHERE verdict IS NOT NULL
GROUP BY 1
ORDER BY 1
