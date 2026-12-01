-- The second question set (40 questions written without sight of the agent), every version on the same
-- model and the paid route. A version with one batch was run once; the others three times.
SELECT CASE WHEN batch LIKE 'set2_phase1%'   THEN '1 phase 1'
            WHEN batch LIKE 'set2_final%'    THEN '2 round 1 final'
            WHEN batch LIKE 'set2_errfix%'   THEN '3 + engine errors reach the model'
            WHEN batch LIKE 'set2_guardfix%' THEN '4 + guard keeps a value no row has'
            WHEN batch LIKE 'set2_context%'  THEN '5 + context layer, first version'
            WHEN batch LIKE 'set2_round2_r%' THEN '6 round 2, tuned on this set (shipped)'
            WHEN batch LIKE 'set2_ctxoff%'   THEN '7 the shipped code with the context layer off'
       END                                                                         AS version,
       count(DISTINCT batch)                                                       AS batches,
       count(*)                                                                    AS runs,
       sum(CASE WHEN verdict IN ('correct', 'correct_refusal') THEN 1 ELSE 0 END)  AS reached,
       sum(CASE WHEN verdict = 'wrong' THEN 1 ELSE 0 END)                          AS wrong,
       sum(CASE WHEN verdict = 'needless_refusal' THEN 1 ELSE 0 END)               AS needless_refusal,
       sum(CASE WHEN verdict = 'failed' THEN 1 ELSE 0 END)                         AS failed,
       round(avg(model_calls), 2)                                                  AS model_calls_per_question,
       round(avg(input_tokens))                                                    AS input_tokens_per_question,
       round(avg(output_tokens))                                                   AS output_tokens_per_question
FROM runs
WHERE verdict IS NOT NULL
GROUP BY 1
ORDER BY 1
