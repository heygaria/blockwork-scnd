import { columns, legend } from '../charts.js';
import { change, count, el, money, perKilo, percent, table } from '../kit.js';

const HOUSE = [['rent', 'Rent', 'one'], ['handling', 'People and machines', 'two-ink'], ['fixed', 'Keeping sites open', 'three']];
const ROAD = [['in', 'Into the warehouses', 'one'], ['out', 'Out to customers', 'two-ink'], ['entry', 'City entry charges', 'three']];

// Today, the planned year as you are, and the planned year with the answer. The last two follow the switches.
export default function fill(box, result, view) {
  const [first, asIs, last] = result.periods;
  const priced = view.now.prices.freight != null;
  const split = (costs, prices, out) => {
    const p = { ...costs, ...prices };
    const share = costs.freight ? (out ?? costs.freight) / costs.freight : 0;
    return { ...p, out: p.freight * share, in: p.freight * (1 - share) };
  };
  view.watch((now) => {
    const fixed = result.switches == null;
    const live = (p, s) => ({ label: p.label, price: s.price, km: s.km, tonnes: now.tonnes, sales: now.sales, parts: split(s.costs, s.prices, s.freight_out) });
    const same = now.stay && !now.net.sites.some((s) => !s.today);
    const plain = (p) => ({ label: p.label, price: p.price, km: p.km, tonnes: p.tonnes, sales: p.sales, parts: split(p.parts, p.prices ?? {}, p.freight_out) });
    const rows = [plain(first), fixed ? plain(asIs) : live(asIs, now.stay)];
    if (last && (fixed || same)) rows.push({ ...plain(last), faded: last.passes === false });
    else if (!same) rows.push(live({ label: `${result.years.then}, with the answer` }, now));
    const heads = rows.map((r, k) => ({ name: k === 0 ? result.years.now : result.years.then, faded: r.faded,
      note: k === 0 ? first.names.join('; ') : k === 1 ? 'as you are' : r.faded ? `with ${last.names.filter((n) => !asIs.names.includes(n)).join('; ') || last.names.join('; ')} ▲ fails the test` : `with ${now.net.sites.filter((s) => !s.today).map((s) => s.name).join('; ') || 'the answer'}` }));
    const marks = (series, line) => [...(series.length > 1 ? series.map(([, name, ink]) => ({ name, ink })) : []), ...(line ? [{ name: line.name, ink: 'dash' }] : [])];
    const chart = (title, unit, series, value, say, line, kind = '') => el('div', { class: `chartcard ${kind}` }, el('h3', {}, title, ' ', el('span', { class: 'small soft' }, unit)),
      legend(marks(series, line)),
      columns(rows.map((r, k) => { const parts = series.map(([id, name, ink]) => ({ name, ink, value: value(r, id) ?? 0 })); return { ...heads[k], parts, total: parts.reduce((sum, p) => sum + p.value, 0) }; }), say, { line }));
    const note = priced ? 'what the client pays' : 'cost before margin';
    const secret = priced ? '' : 'private';
    const some = (list) => list.filter(([id]) => rows.some((r) => r.parts[id] > 0));
    const price = chart('Price', 'a year', [['price', 'Price', 'one']], (r) => r.price, money);
    price.querySelector('.legend').append(`Growth ${change(rows[1].price - rows[0].price, money)}`, ...(rows[2] ? [`${rows[2].faded ? 'Closest change' : 'The answer'} ${change(rows[2].price - rows[1].price, money)}`] : []).map((words) => el('span', {}, words)));
    box.replaceChildren(el('div', { class: 'charts' }, ...[price,
      chart('Warehouses', note, some(HOUSE), (r, id) => r.parts[id], money, null, secret),
      chart('Transport', note, some(ROAD), (r, id) => r.parts[id], money, null, secret),
      rows[0].sales ? chart('Share of sales', 'price ÷ sales', [['s', 'Share', 'one']], (r) => r.price / r.sales, percent, result.target ? { value: result.target, name: `Target ${percent(result.target)}` } : null) : null,
      chart('Price for one kilogram', 'delivered', [['k', 'Price', 'one']], (r) => r.price / r.tonnes, perKilo),
      rows[0].km == null ? null : chart('Average distance', 'warehouse to customer', [['d', 'Km', 'one']], (r) => r.km, (v) => `${Math.round(v)} km`)].filter(Boolean)),
    el('details', {}, el('summary', {}, 'The figures behind these charts'), table([
      ['', (r) => r.label ?? ''], ['Tonnes a year', (r) => count(r.tonnes), true], ['Price a year', (r) => money(r.price), true],
      ...(priced || !view.client ? [...some(HOUSE), ...some(ROAD)].map(([id, name]) => [name, (r) => money(r.parts[id]), true]) : []),
      ...(rows[0].sales ? [['Share of sales', (r) => percent(r.price / r.sales), true]] : []), ['Price a kg', (r) => perKilo(r.price / r.tonnes), true],
    ], rows)));
  });
}
