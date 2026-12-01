-- How many questions reached the stated outcome, per batch and per kind of question.
SELECT batch,
       "set",
       count(*)                                                            AS questions,
       sum(CASE WHEN verdict IN ('correct', 'correct_refusal') THEN 1 ELSE 0 END) AS reached,
       sum(CASE WHEN verdict = 'wrong' THEN 1 ELSE 0 END)                  AS wrong,
       sum(CASE WHEN verdict = 'needless_refusal' THEN 1 ELSE 0 END)       AS needless_refusal,
       sum(CASE WHEN verdict = 'answered_unanswerable' THEN 1 ELSE 0 END)  AS answered_unanswerable,
       sum(CASE WHEN verdict = 'failed' THEN 1 ELSE 0 END)                 AS failed
FROM runs
WHERE verdict IS NOT NULL
GROUP BY batch, "set"
ORDER BY batch, "set"
