// End-of-shift projection and alert rules. Pure functions: the screen uses them, and
// tests/test_shift_app.py runs them in Node to check they agree with the Python reference.

/**
 * Projected good units at the end of the shift.
 * The bottleneck sets the pace of the whole line, so every remaining minute it is stopped is output lost:
 * buffers only move the loss in time. Projection = good units now + pace x bottleneck minutes left.
 * Pace = the bottleneck's units per running hour over the last hour x test first-pass yield over the last hour.
 */
export function projectShift(kpis, stops, asOf, { changeoverStart, changeoverMinutes } = {}, end = 480) {
  const pace = (kpis.bottleneck_units_per_run_hour_last_60 / 60) * (kpis.first_pass_yield_last_60 ?? 1);
  const stopped = new Set();
  for (const s of stops) {
    let start = s.start_minute;
    let dur = s.end_minute - s.start_minute;
    if (s.type === "Changeover") {
      if (changeoverStart != null) start = changeoverStart;
      if (changeoverMinutes != null) dur = changeoverMinutes;
    }
    for (let m = start; m < start + dur; m++) stopped.add(m);
  }
  let minutes = 0;
  for (let m = asOf; m < end; m++) if (!stopped.has(m)) minutes++;
  return { units: kpis.good_units + pace * minutes, minutes, pace: pace * 60 };
}

/** Rules that turn query results into actions for the shift lead. Thresholds are the plant's, not the model's. */
export const RULES = { fpyTarget: 0.95, longStopMinutes: 10, lowCoverMinutes: 5 };

export function alerts(k, stations, buffers, bottleneck) {
  const out = [];
  for (const s of stations) {
    if (s.state === "Down" && s.minutes_in_state >= RULES.longStopMinutes) {
      out.push({ level: "critical", title: `${s.station} down for ${s.minutes_in_state} min`,
                 detail: `${s.reason}.${s.is_bottleneck ? " It is the bottleneck: every minute is lost output." : ""}` });
    }
  }
  if (k.first_pass_yield_last_60 != null && k.first_pass_yield_last_60 < RULES.fpyTarget) {
    out.push({ level: "serious", title: `Test first-pass yield ${(k.first_pass_yield_last_60 * 100).toFixed(0)}% in the last hour`,
               detail: `Target ${RULES.fpyTarget * 100}%. ${k.rework_units} units to rework so far this shift. Check the test bench calibration.` });
  }
  const feed = buffers.find(b => b.from_station === bottleneck);
  const into = buffers.find(b => b.to_station === bottleneck);
  if (into && into.units >= into.capacity) {
    out.push({ level: "warning", title: `Buffer before ${bottleneck} is full (${into.units}/${into.capacity})`,
               detail: `${into.from_station} is waiting on ${bottleneck}. Extra effort upstream won't raise output.` });
  }
  if (feed && feed.minutes_of_cover != null && feed.minutes_of_cover < RULES.lowCoverMinutes) {
    out.push({ level: "warning", title: `Only ${feed.minutes_of_cover.toFixed(0)} min of work after ${bottleneck}`,
               detail: `Downstream stations will starve if ${bottleneck} stops. Keep it running.` });
  }
  return out;
}
