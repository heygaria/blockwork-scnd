// DEMO-22: Scores a network by its average distance to customers, and says whether it keeps the promise and the budget.
// Twin written from the spec, without the Python.

export function run(v, dims) {
  const missing = (x) => x === null || x === undefined;
  const promiseKept = missing(v.coverage) || missing(v.promise_share) || v.coverage >= v.promise_share;
  const inBudget = missing(v.budget) || v.price <= v.budget;
  return { objective: v.customer_km, hard_ok: promiseKept && inBudget ? 1 : 0 };
}
