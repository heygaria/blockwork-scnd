// DEMO-23: A network qualifies when at least the asked share of all tonnes runs through new warehouses.
// Twin written from the spec, without the Python.

export function run(v, dims) {
  const test_value = v.new_share;
  const test_need = v.least_new_share;
  const qualifies = v.new_share > 0 && test_value >= test_need ? 1 : 0;
  return { qualifies, test_value, test_need };
}
