// DEMO-24: A network with a new warehouse qualifies when it cuts freight to customers by at least the asked share.
// Twin written from the spec, without the Python.

export function run(v, dims) {
  const test_value = v.asis_freight_out === 0
    ? 0
    : (v.asis_freight_out - v.freight_out) / v.asis_freight_out;
  const test_need = v.least_saving;
  const qualifies = v.new_share > 0 && test_value >= test_need ? 1 : 0;
  return { qualifies, test_value, test_need };
}
