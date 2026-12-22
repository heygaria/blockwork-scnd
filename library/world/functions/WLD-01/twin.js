// WLD-01: Road distance after detours.
// Takes the measured road km where there is one, else the estimate, and lengthens it by the place's detour.
// Twin written from the spec, without the Python.

export function run(v, dims) {
  const d_road = [];
  for (let j = 0; j < dims.j; j++) {
    const row = [];
    for (let i = 0; i < dims.i; i++) {
      const known = v.known_km != null && v.known_km[j][i] > 0;
      const road = known ? v.known_km[j][i] : v.d_road_plain[j][i];
      row.push(road * v.world_detour[i]);
    }
    d_road.push(row);
  }
  return { d_road };
}
