// DEMO-10: Storage space plus docks as a share of it and one office per hub.
// An empty slot needs none.
// Twin written from the spec, without the Python.

export function run(v, dims) {
  const area_site = v.stock_peak.map((row, j) => {
    if (!(v.is_open[j] > 0)) return 0;
    const storage = row.reduce((sum, tonnes, m) => sum + tonnes / v.tonnes_per_m2[m], 0);
    return storage * (1 + v.dock_share) + v.office_m2;
  });
  return { area_site };
}
