// What every block on the page shares: the switch setting in force, the answer for it, and who is looking.
// Nothing here works anything out. Each setting was run beforehand, and this looks up its row.

export function openView(result) {
  const { switches } = result;
  const watchers = [];
  const expected = switches ? switches.switches.map((s) => s.expected) : [];
  const view = { result, setting: [...expected], client: false, expected };

  const row = (setting) => setting.reduce((at, level, k) => at * switches.sizes[k] + level, 0);

  // One setting's answer. Without switches, the answer at expected numbers stands in for every setting.
  view.at = (setting) => {
    if (!switches) return plain(result);
    const [at, { record }] = [row(setting), switches];
    const get = (name) => (record[name] ? record[name][at] : null);
    const parts = (start) => Object.fromEntries(['freight', 'rent', 'handling', 'fixed', 'entry'].map((p) => [p, get(`${start}_${p}`)]).filter(([, v]) => v != null));
    const side = (start) => (record[`${start}price`] ? {
      price: get(`${start}price`), km: get(`${start}customer_km`), coverage: get(`${start}coverage`), freight_out: get(`${start}freight_out`),
      space: get(`${start}space`), costs: parts(`${start}cost`), prices: parts(`${start}price`),
    } : null);
    return { ...side(''), stay: side('asis_'), net: switches.networks[record.network[at]], meets: record.meets[at] === 1, tonnes: get('tonnes'), sales: get('sales'), space_new: get('space_new'), test: get('test_value') };
  };
  const tell = () => { view.now = view.at(view.setting); watchers.forEach((f) => f(view.now)); };
  view.set = (k, level) => { view.setting[k] = level; tell(); };
  view.all = (setting) => { view.setting = [...setting]; tell(); };
  view.look = (client) => { view.client = client; document.body.classList.toggle('client', client); watchers.forEach((f) => f(view.now)); };
  // Runs now, and again whenever a switch or the view changes.
  view.watch = (f) => { watchers.push(f); f(view.now); };
  view.now = view.at(view.setting);
  view.usual = view.now;
  view.same = (a, b) => a.every((x, k) => x === b[k]);
  return view;
}

function plain(result) {
  const { answer, now, places, periods } = result;
  const stay = periods?.find((p) => p.id === 'as-is');
  const side = (s) => ({ price: s.price, km: s.km, coverage: s.coverage, freight_out: s.freight_out, space: s.area, costs: s.parts, prices: {} });
  return {
    ...side(now), stay: stay ? side(stay) : null, meets: answer.status === 'answer', tonnes: now.tonnes, sales: now.sales, space_new: null, test: null,
    net: { names: answer.names, count: answer.count, sites: answer.sites.map((s) => ({ ...s, today: false })), served_by: places.map((p) => p.site), km: [] },
  };
}

// The warehouses that are new, by name; or what staying means.
export function headlineOf(now) {
  const fresh = now.net.sites.filter((s) => !s.today);
  if (!now.stay) return fresh.map((s) => s.name).join('; ');
  return fresh.length ? fresh.map((s) => s.name).join('; ') : 'Stay as you are';
}
