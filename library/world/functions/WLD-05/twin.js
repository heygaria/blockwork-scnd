// WLD-05: Moves the wage at every hub by the same share.
// Twin written from the spec, without the Python.

export function run(v, dims) {
  return { wage_now: v.wage_rate.map((wage) => wage * v.world_wage) };
}
