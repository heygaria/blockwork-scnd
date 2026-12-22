// DEMO-25 · Goal: shortest distance the budget allows.
// Ranks networks by average distance to a customer, among those that qualify and
// fit the budget. Today's own network is always allowed.
// Twin written from the spec, without the Python.

const given = (x) => x !== null && x !== undefined;

export function run(v, dims) {
  // 1. The cap: a stated budget first, then a share of sales, then nothing.
  let cap = 0;
  if (given(v.budget)) cap = v.budget;
  else if (given(v.sales)) cap = v.sales * v.budget_share;

  // 2. The cheapest network that qualifies always fits.
  const budget_line = Math.max(cap, v.lowest_price);

  // 3. Today's network is allowed whatever it costs; any other must qualify and fit.
  const isToday = v.same_as_today === 1;
  const fits = v.qualifies > 0 && v.price <= budget_line;
  const hard_ok = isToday || fits ? 1 : 0;

  // 4. Lowest wins: the distance itself, for every network.
  return { objective: v.customer_km, hard_ok, budget_line };
}
