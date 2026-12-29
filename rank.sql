-- End-of-shift batch decisions. Each shift starts with a fresh allowance.
-- Only readings are loaded into this database. No outcomes are available.
WITH reference AS (
    SELECT station, AVG(force_n) AS baseline_n
    FROM readings
    WHERE shift <= :cutoff
    GROUP BY station
),
evaluation AS (
    SELECT shift, part_id, force_n, baseline_n,
           force_n - baseline_n AS excess_n
    FROM readings
    LEFT JOIN reference USING (station)
    WHERE shift > :cutoff
)
SELECT shift, part_id, baseline_n,
       ROW_NUMBER() OVER (
           PARTITION BY shift ORDER BY force_n DESC, part_id
       ) AS raw_rank,
       ROW_NUMBER() OVER (
           PARTITION BY shift ORDER BY excess_n DESC, part_id
       ) AS centered_rank
FROM evaluation
ORDER BY shift, part_id;
