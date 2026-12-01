-- Tokens per step: which model call costs most, and how much of the output is hidden reasoning.
SELECT batch,
       step,
       count(*)                          AS calls,
       sum(input_tokens)                 AS input_tokens,
       sum(output_tokens)                AS output_tokens,
       sum(reasoning_tokens)             AS of_which_reasoning,
       round(avg(input_tokens))          AS avg_input,
       round(avg(output_tokens))         AS avg_output,
       round(avg(latency_ms))            AS avg_latency_ms
FROM model_calls
GROUP BY batch, step
ORDER BY batch, input_tokens DESC
