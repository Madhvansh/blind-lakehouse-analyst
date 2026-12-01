-- Each version over its three runs of 36 questions (108 runs): outcome and cost per question.
-- base = Phase 1 behaviour, plan = plan after lookup, guard = plus the text-value guard,
-- loop = one model picking tools freely, values_shown = experiment that sends stored values to the model,
-- small_model = the shipped agent on gpt-oss-20b instead of gpt-oss-120b.
SELECT CASE WHEN batch LIKE 'base%' THEN '1 phase 1 steps'
            WHEN batch LIKE 'plan%' THEN '2 plan after lookup'
            WHEN batch LIKE 'final%' THEN '3 plus text-value guard (shipped)'
            WHEN batch LIKE 'loop%' THEN '4 free tool loop'
            WHEN batch LIKE 'values%' THEN '5 values shown (experiment)'
            ELSE '6 shipped agent, smaller model gpt-oss-20b' END                                  AS version,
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
