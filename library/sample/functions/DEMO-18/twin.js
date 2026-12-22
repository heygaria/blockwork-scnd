// DEMO-18: Picks the hub count with the best result inside the limits, and marks
// every count whose price is too close to call.
// Twin written from the spec, without the Python.

export function run(v, dims) {
  const { counts, by_count_objective: objective, by_count_price: price, by_count_price_doubt: doubt } = v;
  const allowed = v.by_count_hard_ok.map((x) => x > 0);
  let pick = -1;
  for (let n = 0; n < counts.length; n++) {
    if (!allowed[n]) continue;
    const wins = pick < 0 || objective[n] < objective[pick]
      || (objective[n] === objective[pick] && counts[n] < counts[pick]);
    if (wins) pick = n;
  }
  if (pick < 0) return { n_star: 0, tie: counts.map(() => 0) };
  const tie = counts.map((_, n) => {
    const room = Math.sqrt(doubt[n] ** 2 + doubt[pick] ** 2);
    return allowed[n] && Math.abs(price[n] - price[pick]) <= room ? 1 : 0;
  });
  return { n_star: counts[pick], tie };
}
