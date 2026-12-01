-- The renamed twin (evals/twin.py): same rows, same 40 questions, same reference answers, every table and
-- column under a name the benchmark does not use. The same shipped code in all four rows, three runs each.
-- "official" are public TPC-DS queries put into words; "fresh" were written for this project.
SELECT CASE WHEN batch LIKE 'set2_ctxoff%'      THEN '1 catalog only, the benchmark''s own names'
            WHEN batch LIKE 'set2_twin_ctxoff%' THEN '2 catalog only, renamed twin'
            WHEN batch LIKE 'set2_round2_r%'    THEN '3 context layer, the benchmark''s own names'
            WHEN batch LIKE 'set2_twin_ctxon%'  THEN '4 context layer, renamed twin'
       END                                                                                          AS version,
       count(*)                                                                                     AS runs,
       sum(CASE WHEN verdict IN ('correct', 'correct_refusal') THEN 1 ELSE 0 END)                   AS reached,
       sum(CASE WHEN "set" = 'official' AND verdict = 'correct' THEN 1 ELSE 0 END)                  AS official_reached,
       sum(CASE WHEN "set" = 'official' THEN 1 ELSE 0 END)                                          AS official_runs,
       sum(CASE WHEN "set" = 'fresh' AND verdict IN ('correct', 'correct_refusal') THEN 1 ELSE 0 END) AS fresh_reached,
       sum(CASE WHEN "set" = 'fresh' THEN 1 ELSE 0 END)                                             AS fresh_runs,
       round(avg(model_calls), 2)                                                                   AS model_calls_per_question
FROM runs
WHERE verdict IS NOT NULL
GROUP BY 1
ORDER BY 1
