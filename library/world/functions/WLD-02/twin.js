// WLD-02: Adds the days a disruption delays supply to the days of safety cover.
// Twin written from the spec, without the Python.

export function run(v, dims) {
  return { cover_days: v.safety_days.map((days) => days + v.world_delay_days) };
}
