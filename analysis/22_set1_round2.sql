-- The first 36 questions again: the round 1 final agent and the shipped round 2 agent, three runs each.
SELECT CASE WHEN batch LIKE 'final_r%' THEN '1 round 1 final' ELSE '2 round 2 (shipped)' END  AS version,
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
