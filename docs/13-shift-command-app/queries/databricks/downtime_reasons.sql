-- Stop minutes so far this shift by station and reason. Parameters: :shift_id, :as_of.
SELECT station, reason,
       CASE WHEN state = 'Changeover' THEN 'Planned' ELSE 'Unplanned' END AS kind,
       MEASURE(down_minutes) + MEASURE(changeover_minutes) AS minutes
FROM shift_command.line_metrics
WHERE shift_id = :shift_id AND ts < :as_of AND state IN ('Down', 'Changeover')
GROUP BY ALL
ORDER BY minutes DESC
