// DEMO-13: Yearly freight, rent, handling and fixed cost, kept apart.
// Twin written from the spec, without the Python.

const sum = (list) => list.reduce((total, x) => total + x, 0);

export function run(v, dims) {
  return {
    cost_freight: sum(v.lane_cost),
    cost_rent: sum(v.area_site.map((area, j) => area * v.rent_now[j] * 12)),
    cost_handling: sum(v.site_volume.map(sum)) * v.handling_per_tonne,
    cost_fixed: v.n_sites * v.site_fixed,
  };
}
