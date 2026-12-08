-- Headline numbers for the shift, as of a point in time. Parameters: :shift_id, :as_of (TIMESTAMP).
WITH shift AS (
  SELECT start_ts, LEAST(60, GREATEST(1, timestampdiff(MINUTE, start_ts, :as_of))) AS window_minutes
  FROM shift_command.dim_shift WHERE shift_id = :shift_id
),
to_now AS (
  SELECT MEASURE(good_units) AS good_units, MEASURE(rework_units_total) AS rework_units,
         MEASURE(bottleneck_availability) AS availability, MEASURE(bottleneck_performance) AS performance,
         MEASURE(first_pass_yield) AS quality, MEASURE(line_oee) AS oee
  FROM shift_command.line_metrics
  WHERE shift_id = :shift_id AND ts < :as_of
),
last_60 AS (
  SELECT MEASURE(good_units) AS good_units, MEASURE(bottleneck_units_per_run_hour) AS bottleneck_rate,
         MEASURE(first_pass_yield) AS fpy
  FROM shift_command.line_metrics
  WHERE shift_id = :shift_id AND ts >= :as_of - INTERVAL 60 MINUTES AND ts < :as_of
),
plan_to_now AS (
  SELECT MEASURE(plan_units_total) AS plan_to_now
  FROM shift_command.plan_metrics WHERE shift_id = :shift_id AND ts < :as_of
),
plan_shift AS (
  SELECT MEASURE(plan_units_total) AS plan_shift
  FROM shift_command.plan_metrics WHERE shift_id = :shift_id
)
SELECT n.good_units, pn.plan_to_now AS plan_units_to_now, ps.plan_shift AS plan_units_shift, n.rework_units,
       n.availability, n.performance, n.quality, n.oee,
       l.good_units * 60 / s.window_minutes AS good_units_per_hour_last_60,
       l.bottleneck_rate AS bottleneck_units_per_run_hour_last_60,
       l.fpy AS first_pass_yield_last_60
FROM to_now n CROSS JOIN last_60 l CROSS JOIN plan_to_now pn CROSS JOIN plan_shift ps CROSS JOIN shift s
