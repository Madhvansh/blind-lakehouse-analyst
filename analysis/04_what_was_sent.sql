-- What the model was sent, by where the text came from. This is the privacy table and the cost table at once.
SELECT batch,
       origin,
       count(*)                     AS parts,
       sum(chars)                   AS characters,
       round(100.0 * sum(chars) / sum(sum(chars)) OVER (PARTITION BY batch), 1) AS percent_of_all_sent,
       count(DISTINCT text)         AS distinct_texts
FROM sent_parts
GROUP BY batch, origin
ORDER BY batch, characters DESC
