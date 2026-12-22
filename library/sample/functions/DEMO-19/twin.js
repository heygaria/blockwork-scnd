// DEMO-19: Fills one truck size on each route, sends the rest on the cheapest truck that can carry it, and keeps the cheapest main size.
// Twin written from the spec, without the Python.

export function run(v, dims) {
  const lane_cost = [];
  const lane_trips = [];
  v.volume_now.forEach((row, i) => {
    const month = row.reduce((sum, tonnes) => sum + tonnes, 0) / 12;
    if (!(month > 0)) {
      lane_cost.push(0);
      lane_trips.push(0);
      return;
    }
    const out = v.is_customer[i] > 0;
    const start = out ? v.fleet_out_start : v.fleet_in_start;
    const perKm = out ? v.fleet_out_km : v.fleet_in_km;
    const least = out ? v.fleet_out_min : v.fleet_in_min;
    const load = out ? v.fleet_out_load : v.fleet_in_load;

    const trip = [];
    const cap = [];
    for (let b = 0; b < load.length; b++) {
      trip.push(Math.max(least[b], start[b] + perKm[b] * v.serve_km[i]));
      cap.push(load[b] * v.truck_fill);
    }

    let bestBill = Infinity;
    let bestTrucks = 0;
    for (let a = 0; a < cap.length; a++) {
      const full = Math.floor(month / cap[a] + 0.000000001);
      const rest = month - full * cap[a];
      let bill = full * trip[a];
      let trucks = full;
      if (rest > 0.000001) {
        let last = Infinity;
        for (let b = 0; b < cap.length; b++) {
          if (cap[b] + 0.000001 >= rest && trip[b] < last) last = trip[b];
        }
        bill += last;
        trucks += 1;
      }
      // Strictly smaller, so the first size keeps an equal bill.
      if (bill < bestBill) {
        bestBill = bill;
        bestTrucks = trucks;
      }
    }
    lane_cost.push(bestBill * 12 * v.freight_deal * v.world_freight);
    lane_trips.push(bestTrucks * 12);
  });
  return { lane_cost, lane_trips };
}
