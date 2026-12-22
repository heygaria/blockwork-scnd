// DEMO-05: Yearly tonnes of the customers each hub serves.
// Twin written from the spec, without the Python.

export function run(v, dims) {
  const site_volume = v.serves.map((serves) =>
    Array.from({ length: dims.m }, (_, m) => {
      let tonnes = 0;
      for (let i = 0; i < dims.i; i++) {
        if (v.is_customer[i] > 0) tonnes += serves[i] * v.volume_now[i][m];
      }
      return tonnes;
    }));
  return { site_volume };
}
