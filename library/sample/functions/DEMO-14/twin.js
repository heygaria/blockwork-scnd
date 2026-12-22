// DEMO-14: Yearly price: the four costs plus the margin, and how far it could be off.
// Twin written from the spec, without the Python.

export function run(v, dims) {
  const price = (v.cost_freight + v.cost_rent + v.cost_handling + v.cost_fixed) * (1 + v.margin);
  return { price, price_doubt: price * v.cost_doubt };
}
