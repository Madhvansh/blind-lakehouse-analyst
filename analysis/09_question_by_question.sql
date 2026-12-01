-- Three runs of each question on each version (paid route, same model). Shows what each change fixed and
-- what it broke. Only questions that did not reach the outcome in all nine runs are listed.
SELECT id,
       category,
       sum(CASE WHEN batch LIKE 'base%'  AND verdict IN ('correct', 'correct_refusal') THEN 1 ELSE 0 END) AS phase1_of_3,
       sum(CASE WHEN batch LIKE 'plan%'  AND verdict IN ('correct', 'correct_refusal') THEN 1 ELSE 0 END) AS plan_fix_of_3,
       sum(CASE WHEN batch LIKE 'guard%' AND verdict IN ('correct', 'correct_refusal') THEN 1 ELSE 0 END) AS guard_of_3
FROM runs
WHERE batch LIKE 'base%' OR batch LIKE 'plan%' OR batch LIKE 'guard%'
GROUP BY id, category
HAVING sum(CASE WHEN verdict IN ('correct', 'correct_refusal') THEN 1 ELSE 0 END) < 9
ORDER BY id
