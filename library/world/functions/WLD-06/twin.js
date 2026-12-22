// WLD-06: Scales yearly trips and tonnes together, so trucks stay as full as before.
// Twin written from the spec, without the Python.

export function run(v, dims) {
  return {
    trips_now: v.trips.map((trips) => trips * v.world_demand),
    volume_now: v.volume.map((row) => row.map((tonnes) => tonnes * v.world_demand)),
  };
}
