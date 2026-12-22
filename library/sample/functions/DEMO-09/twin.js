// DEMO-09: Space from the tonnes one square metre holds. An empty slot needs none.
// Twin written from the spec, without the Python.

export function run(v, dims) {
  const area_site = v.stock_peak.map((row, j) =>
    (v.is_open[j] > 0 ? row.reduce((sum, tonnes, m) => sum + tonnes / v.tonnes_per_m2[m], 0) : 0));
  return { area_site };
}
