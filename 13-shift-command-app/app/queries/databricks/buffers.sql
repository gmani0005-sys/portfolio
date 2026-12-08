-- Work in progress between stations and minutes of cover for the next station. Parameters: :shift_id, :as_of.
WITH level AS (
  SELECT buffer_id, units
  FROM shift_command.fact_buffer_minute
  WHERE shift_id = :shift_id AND ts = :as_of - INTERVAL 1 MINUTE
),
pace AS (
  SELECT station, MEASURE(units_processed) / NULLIF(MEASURE(run_minutes), 0) AS units_per_minute
  FROM shift_command.line_metrics
  WHERE shift_id = :shift_id AND ts >= :as_of - INTERVAL 60 MINUTES AND ts < :as_of
  GROUP BY ALL
)
SELECT b.buffer_id, b.from_station, b.to_station, b.capacity, l.units,
       l.units / NULLIF(p.units_per_minute, 0) AS minutes_of_cover
FROM shift_command.dim_buffer b
JOIN level l USING (buffer_id)
LEFT JOIN pace p ON p.station = b.to_station
ORDER BY b.buffer_id
