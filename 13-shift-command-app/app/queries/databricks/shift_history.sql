-- Previous late shifts: good units by the same point in the shift, and at the end. Parameters: :shift_id, :as_of.
WITH cur AS (
  SELECT timestampdiff(MINUTE, start_ts, :as_of) AS as_of_minute
  FROM shift_command.dim_shift WHERE shift_id = :shift_id
),
by_now AS (
  SELECT shift_id, MEASURE(good_units) AS good_units_by_now
  FROM shift_command.line_metrics
  WHERE shift_id < :shift_id AND minute < (SELECT as_of_minute FROM cur)
  GROUP BY ALL
),
whole AS (
  SELECT shift_id, MEASURE(good_units) AS good_units_shift
  FROM shift_command.line_metrics
  WHERE shift_id < :shift_id
  GROUP BY ALL
)
SELECT w.shift_id, to_date(substr(w.shift_id, 1, 8), 'yyyyMMdd') AS date, b.good_units_by_now, w.good_units_shift
FROM whole w JOIN by_now b USING (shift_id)
ORDER BY w.shift_id
