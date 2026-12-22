// DEMO-17: Goal of the most orders inside the promise without passing the budget.
// Lower is better everywhere, so the objective is minus the coverage.
// Twin written from the spec, without the Python.

export function run(v, dims) {
  return { objective: 0 - v.coverage, hard_ok: v.price <= v.budget ? 1 : 0 };
}
