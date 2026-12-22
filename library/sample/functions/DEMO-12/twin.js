// DEMO-12: Freight by hired truck: the whole truck, both ways, full or empty.
// Twin written from the spec, without the Python.

export function run(v, dims) {
  const lane_cost = v.serve_km.map((km, i) => {
    const customer = v.is_customer[i] > 0;
    const rate = customer ? v.rate_out_now : v.rate_in_now;
    const payload = customer ? v.payload_out : v.payload_in;
    return v.trips_now[i] * 2 * km * rate * payload;
  });
  return { lane_cost };
}
