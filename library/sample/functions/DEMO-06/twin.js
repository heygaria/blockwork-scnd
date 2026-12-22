// DEMO-06: Stock as the same days of cover at every hub.
// Twin written from the spec, without the Python.

const DAYS_PER_YEAR = 365;

export function run(v, dims) {
  return {
    stock: v.site_volume.map((row) =>
      row.map((tonnes, m) => (tonnes / DAYS_PER_YEAR) * (v.cycle_days[m] + v.cover_days[m]))),
  };
}
