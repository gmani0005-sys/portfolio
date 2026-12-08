-- One row per station: current state, minutes in that state, and shift-to-date OEE parts. Parameters: :shift_id, :as_of.
WITH last_minute AS (
  SELECT station, state, reason
  FROM shift_command.fact_station_minute
  WHERE shift_id = :shift_id AND ts = :as_of - INTERVAL 1 MINUTE
),
last_change AS (
  SELECT f.station, MAX(f.ts) AS last_other_ts
  FROM shift_command.fact_station_minute f JOIN last_minute m ON m.station = f.station
  WHERE f.shift_id = :shift_id AND f.ts < :as_of AND f.state <> m.state
  GROUP BY f.station
),
to_now AS (
  SELECT station, seq, is_bottleneck, MEASURE(units_processed) - MEASURE(rework_units_total) AS units_out,
         MEASURE(down_minutes) AS down_minutes, MEASURE(availability) AS availability, MEASURE(performance) AS performance
  FROM shift_command.line_metrics WHERE shift_id = :shift_id AND ts < :as_of GROUP BY ALL
),
last_60 AS (
  SELECT station, MEASURE(units_processed) - MEASURE(rework_units_total) AS units_last_60
  FROM shift_command.line_metrics
  WHERE shift_id = :shift_id AND ts >= :as_of - INTERVAL 60 MINUTES AND ts < :as_of GROUP BY ALL
)
SELECT t.station, t.seq, m.state, m.reason,
       COALESCE(timestampdiff(MINUTE, c.last_other_ts, :as_of) - 1,
                timestampdiff(MINUTE, (SELECT start_ts FROM shift_command.dim_shift WHERE shift_id = :shift_id), :as_of)) AS minutes_in_state,
       t.units_out, l.units_last_60, t.down_minutes, t.availability, t.performance, t.is_bottleneck
FROM to_now t
JOIN last_minute m USING (station)
LEFT JOIN last_change c USING (station)
LEFT JOIN last_60 l USING (station)
ORDER BY t.seq
