-- Where the run time of a batch goes: waiting after a refusal (HTTP 429), waiting for room in the shared
-- token budget before sending, the model itself, or the query engine. Run time is summed over the parallel
-- runs, so it is larger than the wall-clock time (see 12_wall_clock.sql).
WITH model AS (SELECT batch, sum(latency_ms) AS model_ms FROM model_calls GROUP BY batch),
     refused AS (SELECT batch, sum(wait_ms) AS ms, count(*) AS n FROM retries WHERE status = '429' GROUP BY batch),
     queued AS (SELECT batch, sum(wait_ms) AS ms FROM budget_waits GROUP BY batch),
     tools AS (SELECT batch, sum(latency_ms) AS engine_ms FROM tool_calls GROUP BY batch),
     total AS (SELECT batch, sum(total_ms) AS run_ms, count(*) AS runs FROM runs GROUP BY batch)
SELECT total.batch,
       total.runs,
       round(total.run_ms / 1000.0)                    AS run_seconds,
       coalesce(refused.n, 0)                          AS refusals_429,
       round(coalesce(refused.ms, 0) / 1000.0)         AS seconds_waiting_after_refusal,
       round(coalesce(queued.ms, 0) / 1000.0)          AS seconds_waiting_for_budget,
       round(model.model_ms / 1000.0)                  AS seconds_in_model,
       round(tools.engine_ms / 1000.0, 1)              AS seconds_in_engine,
       round(100.0 * (coalesce(refused.ms, 0) + coalesce(queued.ms, 0)) / total.run_ms) AS percent_waiting
FROM total
JOIN model ON model.batch = total.batch
JOIN tools ON tools.batch = total.batch
LEFT JOIN refused ON refused.batch = total.batch
LEFT JOIN queued ON queued.batch = total.batch
ORDER BY total.batch
