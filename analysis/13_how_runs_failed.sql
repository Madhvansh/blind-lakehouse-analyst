-- Every failed run: which model call was given up, on which attempt, with which status, and how many
-- refusals (HTTP 429) the run had collected by then. Run file names are in runs/<batch>/.
SELECT e.batch, e.id, e.step, e.status, e.attempt AS gave_up_on_attempt,
       (SELECT count(*) FROM retries r WHERE r.batch = e.batch AND r.run = e.run AND r.status = '429') AS refusals_before,
       e.run AS run_file
FROM model_errors e
ORDER BY e.batch, e.id
