// WLD-03: Moves truck rates and minimum charges together, as a freight shock would.
// Twin written from the spec, without the Python.

export function run(v, dims) {
  return {
    rate_out_now: v.rate_out * v.world_freight,
    min_out_now: v.min_out * v.world_freight,
    rate_in_now: v.rate_in * v.world_freight,
    min_in_now: v.min_in * v.world_freight,
  };
}
