-- The final agent by kind of question. "official" questions use official TPC-DS queries as reference; those
-- queries are public, so a model may partly recall them. "fresh" questions were written for this project.
SELECT "set",
       CASE WHEN expect = 'refuse' THEN 'should refuse' ELSE 'should answer' END    AS expected,
       count(*)                                                                    AS runs,
       sum(CASE WHEN verdict IN ('correct', 'correct_refusal') THEN 1 ELSE 0 END)  AS reached,
       sum(CASE WHEN verdict = 'wrong' THEN 1 ELSE 0 END)                          AS wrong,
       sum(CASE WHEN verdict = 'needless_refusal' THEN 1 ELSE 0 END)               AS needless_refusal,
       sum(CASE WHEN verdict = 'answered_unanswerable' THEN 1 ELSE 0 END)          AS answered_unanswerable
FROM runs
WHERE verdict IS NOT NULL
GROUP BY "set", 2
ORDER BY "set", 2
