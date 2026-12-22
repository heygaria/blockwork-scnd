// DEMO-14: Four costs plus the margin, with city entry charges passed on at cost, and how far the total could be off.
// Twin written from the spec, without the Python.

export function run(v, dims) {
  const entry = v.cost_entry ?? 0;
  const cost = v.cost_freight + v.cost_rent + v.cost_handling + v.cost_fixed;
  const price = cost * (1 + v.margin) + entry;
  return { price, price_doubt: price * v.cost_doubt };
}
