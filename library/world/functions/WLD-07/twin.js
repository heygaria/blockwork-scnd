// WLD-07: Adds the days a disruption delays supply to the usual lead time.
// Twin written from the spec, without the Python.

export function run(v, dims) {
  return { lead_days_now: v.lead_days.map((days) => days + v.world_delay_days) };
}
