// DEMO-08: Raises stock to the busiest weeks of the year.
// Twin written from the spec, without the Python.

export function run(v, dims) {
  return { stock_peak: v.stock.map((row) => row.map((tonnes, m) => tonnes * v.peak_factor[m])) };
}
