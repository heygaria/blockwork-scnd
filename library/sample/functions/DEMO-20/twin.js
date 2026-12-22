// DEMO-20: Charges every truck that enters a city, by the tonnes each warehouse handles.
// Twin written from the spec, without the Python.

export function run(v, dims) {
  if (v.entry_load === 0) return { cost_entry: 0 };
  const cost_entry = v.site_volume.reduce((sum, row, j) => {
    const tonnes = row.reduce((all, t) => all + t, 0);
    return sum + v.entry_charge[j] * tonnes / v.entry_load;
  }, 0);
  return { cost_entry };
}
