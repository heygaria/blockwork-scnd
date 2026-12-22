// DEMO-21: The distance an average tonne travels to its customer, the freight paid for it, and the share of tonnes through new warehouses.
// Twin written from the spec, without the Python.

export function run(v, dims) {
  const total = (row) => row.reduce((sum, tonnes) => sum + tonnes, 0);

  let tonneKm = 0;
  let customerTonnes = 0;
  let freight_out = 0;
  v.volume_now.forEach((row, i) => {
    if (!(v.is_customer[i] > 0)) return;
    const tonnes = total(row);
    tonneKm += tonnes * v.serve_km[i];
    customerTonnes += tonnes;
    freight_out += v.lane_cost[i];
  });

  let newTonnes = 0;
  let allTonnes = 0;
  v.site_volume.forEach((row, j) => {
    const tonnes = total(row);
    allTonnes += tonnes;
    if (v.is_today[j] === 0) newTonnes += tonnes;
  });

  return {
    // The spec gives no value for a study with no customer tonnes; 0 is used here.
    customer_km: customerTonnes === 0 ? 0 : tonneKm / customerTonnes,
    freight_out,
    new_share: allTonnes === 0 ? 0 : newTonnes / allTonnes,
  };
}
