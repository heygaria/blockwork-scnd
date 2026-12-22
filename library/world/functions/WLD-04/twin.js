// WLD-04: Moves the rent at every hub by the same share.
// Twin written from the spec, without the Python.

export function run(v, dims) {
  return { rent_now: v.rent_rate.map((rent) => rent * v.world_rent) };
}
