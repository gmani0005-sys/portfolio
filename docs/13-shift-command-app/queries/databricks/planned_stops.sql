-- Planned stops for the shift. The meal break is one line-wide stop. Parameter: :shift_id.
SELECT CASE WHEN type = 'Break' THEN 'Whole line' ELSE MAX(station) END AS station,
       type, reason, start AS start_minute, `end` AS end_minute
FROM shift_command.fact_planned_stop
WHERE shift_id = :shift_id
GROUP BY type, reason, start, `end`
ORDER BY start_minute
