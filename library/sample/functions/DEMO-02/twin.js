// DEMO-02: Road distance as the straight line times one road factor.
// Twin written from the spec, without the Python.

export function run(v, dims) {
  return { d_road_plain: v.d_line.map((row) => row.map((km) => km * v.road_factor)) };
}
