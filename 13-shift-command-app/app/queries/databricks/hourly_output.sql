-- Good units and plan by hour of the shift. Parameters: :shift_id, :as_of.
WITH plan AS (
  SELECT hour, MEASURE(plan_units_total) AS plan_units
  FROM shift_command.plan_metrics WHERE shift_id = :shift_id GROUP BY ALL
),
actual AS (
  SELECT hour, MEASURE(good_units) AS good_units, MEASURE(rework_units_total) AS rework_units
  FROM shift_command.line_metrics WHERE shift_id = :shift_id AND ts < :as_of GROUP BY ALL
)
SELECT p.hour, p.plan_units, a.good_units, a.rework_units
FROM plan p LEFT JOIN actual a USING (hour)
ORDER BY p.hour
