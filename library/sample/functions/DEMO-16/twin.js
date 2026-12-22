// DEMO-16: Goal of the lowest yearly cost inside the promise and the budget.
// Twin written from the spec, without the Python.

const given = (x) => x !== null && x !== undefined;

export function run(v, dims) {
  const promiseMet = !(given(v.coverage) && given(v.promise_share)) || v.coverage >= v.promise_share;
  const budgetMet = !given(v.budget) || v.price <= v.budget;
  return { objective: v.price, hard_ok: promiseMet && budgetMet ? 1 : 0 };
}
