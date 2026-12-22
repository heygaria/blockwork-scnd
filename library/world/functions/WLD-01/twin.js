// WLD-01: Lengthens the road to every place a disruption cuts off, by its detour.
// Twin written from the spec, without the Python.

export function run(v, dims) {
  return { d_road: v.d_road_plain.map((row) => row.map((km, i) => km * v.world_detour[i])) };
}
