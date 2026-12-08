-- Governed OEE metrics for dashboards, SQL and Genie.
-- Ratios are built from additive components with MEASURE(), so OEE stays correct
-- at any grain (machine, line, plant, shift, day). Hourly OEE is never averaged.

CREATE OR REPLACE VIEW manufacturing.oee.oee_metrics
WITH METRICS
LANGUAGE YAML
AS $$
  version: 1.1
  source: manufacturing.oee.gold_oee_hourly
  comment: "Overall Equipment Effectiveness (Availability x Performance x Quality)"
  dimensions:
    - name: Production Date
      expr: production_date
    - name: Production Week
      expr: "DATE_TRUNC('WEEK', production_date)"
    - name: Shift
      expr: shift
    - name: Plant
      expr: plant
    - name: Line
      expr: line
    - name: Machine Type
      expr: machine_type
    - name: Machine
      expr: machine_id
  measures:
    - name: Planned Minutes
      expr: SUM(planned_minutes)
    - name: Run Minutes
      expr: SUM(run_minutes)
    - name: Downtime Minutes
      expr: SUM(down_minutes)
    - name: Good Units
      expr: SUM(good_units)
    - name: Total Units
      expr: SUM(total_units)
    - name: Ideal Units
      expr: SUM(ideal_units)
    - name: Availability
      expr: "MEASURE(`Run Minutes`) / NULLIF(MEASURE(`Planned Minutes`), 0)"
      comment: "Run time / planned production time"
    - name: Performance
      expr: "LEAST(1.0, MEASURE(`Total Units`) / NULLIF(MEASURE(`Ideal Units`), 0))"
      comment: "Actual output / output at ideal rate during run time"
    - name: Quality
      expr: "MEASURE(`Good Units`) / NULLIF(MEASURE(`Total Units`), 0)"
      comment: "First-pass yield"
    - name: OEE
      expr: "MEASURE(Availability) * MEASURE(Performance) * MEASURE(Quality)"
      comment: "World-class benchmark is about 0.85"
    - name: Scrap Rate
      expr: "1 - MEASURE(Quality)"
$$;

-- Example: OEE by plant and shift for last week
-- SELECT `Plant`, `Shift`, MEASURE(`OEE`) AS oee, MEASURE(`Availability`) AS availability
-- FROM manufacturing.oee.oee_metrics
-- WHERE `Production Date` >= current_date() - INTERVAL 7 DAYS
-- GROUP BY ALL ORDER BY oee;
