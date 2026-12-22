// DEMO-15: How far the promise reaches, and the share of customers' orders inside it.
// Twin written from the spec, without the Python.

export function run(v, dims) {
  const reach_km = Math.max(v.promise_hours - v.stop_hours, 0) * v.speed_now;
  let inReach = 0;
  let total = 0;
  for (let i = 0; i < dims.i; i++) {
    if (!(v.is_customer[i] > 0)) continue;
    total += v.orders[i];
    if (v.serve_km[i] <= reach_km) inReach += v.orders[i];
  }
  return { reach_km, coverage: total > 0 ? inReach / total : 0 };
}
