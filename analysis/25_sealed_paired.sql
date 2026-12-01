-- Sealed set, question by question. Each question has three runs per version; a version's score on a
-- question is how many of its three runs reached the outcome. For each pair of versions: on how many of the
-- 30 questions the first did better, worse, or the same. A total can hide a handful of questions moving.
WITH scored AS (
    SELECT id,
           sum(CASE WHEN batch LIKE 'sealed_round2%' AND verdict IN ('correct', 'correct_refusal') THEN 1 ELSE 0 END) AS shipped,
           sum(CASE WHEN batch LIKE 'sealed_ctxoff%' AND verdict IN ('correct', 'correct_refusal') THEN 1 ELSE 0 END) AS layer_off,
           sum(CASE WHEN batch LIKE 'sealed_final%'  AND verdict IN ('correct', 'correct_refusal') THEN 1 ELSE 0 END) AS round1,
           sum(CASE WHEN batch LIKE 'sealed_phase1%' AND verdict IN ('correct', 'correct_refusal') THEN 1 ELSE 0 END) AS phase1
    FROM runs
    WHERE verdict IS NOT NULL
    GROUP BY id
)
SELECT '1 shipped against the same code with the layer off' AS comparison,
       sum(CASE WHEN shipped > layer_off THEN 1 ELSE 0 END) AS questions_better,
       sum(CASE WHEN shipped < layer_off THEN 1 ELSE 0 END) AS questions_worse,
       sum(CASE WHEN shipped = layer_off THEN 1 ELSE 0 END) AS questions_same,
       sum(shipped) AS runs_first, sum(layer_off) AS runs_second
FROM scored
UNION ALL
SELECT '2 layer off (both fixes) against round 1',
       sum(CASE WHEN layer_off > round1 THEN 1 ELSE 0 END), sum(CASE WHEN layer_off < round1 THEN 1 ELSE 0 END),
       sum(CASE WHEN layer_off = round1 THEN 1 ELSE 0 END), sum(layer_off), sum(round1)
FROM scored
UNION ALL
SELECT '3 shipped against round 1',
       sum(CASE WHEN shipped > round1 THEN 1 ELSE 0 END), sum(CASE WHEN shipped < round1 THEN 1 ELSE 0 END),
       sum(CASE WHEN shipped = round1 THEN 1 ELSE 0 END), sum(shipped), sum(round1)
FROM scored
UNION ALL
SELECT '4 round 1 against phase 1',
       sum(CASE WHEN round1 > phase1 THEN 1 ELSE 0 END), sum(CASE WHEN round1 < phase1 THEN 1 ELSE 0 END),
       sum(CASE WHEN round1 = phase1 THEN 1 ELSE 0 END), sum(round1), sum(phase1)
FROM scored
ORDER BY 1
