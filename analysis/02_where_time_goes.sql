-- Where the wall-clock time of a batch goes: waiting on the provider's rate limit, the model itself,
-- or the query engine. "The step that costs most" in time.
WITH model AS (SELECT batch, sum(latency_ms) AS model_ms, count(*) AS model_calls FROM model_calls GROUP BY batch),
     waits AS (SELECT batch, sum(wait_ms) AS wait_ms, count(*) AS retries FROM retries GROUP BY batch),
     tools AS (SELECT batch, sum(latency_ms) AS engine_ms FROM tool_calls GROUP BY batch),
     total AS (SELECT batch, sum(total_ms) AS run_ms, count(*) AS runs FROM runs GROUP BY batch)
SELECT total.batch,
       total.runs,
       round(total.run_ms / 1000.0, 1)                 AS run_seconds,
       coalesce(waits.retries, 0)                      AS rate_limit_retries,
       round(coalesce(waits.wait_ms, 0) / 1000.0, 1)   AS seconds_waiting,
       round(model.model_ms / 1000.0, 1)               AS seconds_in_model,
       round(tools.engine_ms / 1000.0, 1)              AS seconds_in_engine,
       round(100.0 * coalesce(waits.wait_ms, 0) / total.run_ms, 1) AS percent_waiting
FROM total
JOIN model ON model.batch = total.batch
JOIN tools ON tools.batch = total.batch
LEFT JOIN waits ON waits.batch = total.batch
ORDER BY total.batch
