-- Second question set, question by question: runs that reached the outcome, out of three, for Phase 1,
-- the round 1 final agent, the shipped round 2 agent, and the shipped code with the context layer off.
-- Only questions where the four differ are listed.
SELECT id, category,
       sum(CASE WHEN batch LIKE 'set2_phase1%'   AND verdict IN ('correct', 'correct_refusal') THEN 1 ELSE 0 END) AS phase1_of_3,
       sum(CASE WHEN batch LIKE 'set2_final%'    AND verdict IN ('correct', 'correct_refusal') THEN 1 ELSE 0 END) AS round1_of_3,
       sum(CASE WHEN batch LIKE 'set2_round2_r%' AND verdict IN ('correct', 'correct_refusal') THEN 1 ELSE 0 END) AS round2_of_3,
       sum(CASE WHEN batch LIKE 'set2_ctxoff%'   AND verdict IN ('correct', 'correct_refusal') THEN 1 ELSE 0 END) AS context_off_of_3
FROM runs
WHERE verdict IS NOT NULL
GROUP BY id, category
HAVING NOT (sum(CASE WHEN batch LIKE 'set2_phase1%' AND verdict IN ('correct', 'correct_refusal') THEN 1 ELSE 0 END) = 3
        AND sum(CASE WHEN batch LIKE 'set2_final%' AND verdict IN ('correct', 'correct_refusal') THEN 1 ELSE 0 END) = 3
        AND sum(CASE WHEN batch LIKE 'set2_round2_r%' AND verdict IN ('correct', 'correct_refusal') THEN 1 ELSE 0 END) = 3
        AND sum(CASE WHEN batch LIKE 'set2_ctxoff%' AND verdict IN ('correct', 'correct_refusal') THEN 1 ELSE 0 END) = 3)
ORDER BY id
