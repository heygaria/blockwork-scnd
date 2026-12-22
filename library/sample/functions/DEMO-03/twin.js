// DEMO-03: Road distance as if every road ran north-south or east-west.
// Twin written from the spec, without the Python.

const KM_PER_DEGREE = 111.2;

function gridKm(latA, lonA, latB, lonB) {
  const meanLat = (((latA + latB) / 2) * Math.PI) / 180;
  const northSouth = Math.abs(latA - latB) * KM_PER_DEGREE;
  const eastWest = Math.abs(lonA - lonB) * KM_PER_DEGREE * Math.cos(meanLat);
  return northSouth + eastWest;
}

export function run(v, dims) {
  return {
    d_road_plain: v.site_lat.map((lat, j) =>
      v.node_lat.map((nodeLat, i) => gridKm(lat, v.site_lon[j], nodeLat, v.node_lon[i]))),
  };
}
