// DEMO-07: Stock whose safety cover grows with the square root of the hub count.
// Twin written from the spec, without the Python.

const DAYS_PER_YEAR = 365;

export function run(v, dims) {
  const split = Math.sqrt(v.n_sites);
  return {
    stock: v.site_volume.map((row) =>
      row.map((tonnes, m) => (tonnes / DAYS_PER_YEAR) * (v.cycle_days[m] + v.cover_days[m] * split))),
  };
}
