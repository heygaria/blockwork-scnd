// WLD-08: Slows or speeds every truck by the same share.
// Twin written from the spec, without the Python.

export function run(v, dims) {
  return { speed_now: v.speed_kmph * v.world_speed };
}
