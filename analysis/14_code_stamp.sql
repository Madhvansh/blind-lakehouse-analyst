-- The code version each run recorded. Phase 1 stamped every run "+dirty" (modified) because it counted the
-- run's own new log file as a change; later versions read tracked files only, once, when the code loads.
SELECT batch, code, count(*) AS runs
FROM runs
GROUP BY batch, code
ORDER BY batch, code
