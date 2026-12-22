// DEMO-11: Freight by tonne-kilometre, with a minimum charge per trip.
// Twin written from the spec, without the Python.

export function run(v, dims) {
  const lane_cost = v.serve_km.map((km, i) => {
    const customer = v.is_customer[i] > 0;
    const rate = customer ? v.rate_out_now : v.rate_in_now;
    const minimum = customer ? v.min_out_now : v.min_in_now;
    return v.trips_now[i] * Math.max(rate * v.tonnes_per_trip[i] * km, minimum);
  });
  return { lane_cost };
}
