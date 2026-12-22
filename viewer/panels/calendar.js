import { area, count, el, list, many, money, percent, table } from '../kit.js';

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const EFFECT = { detour: ['Road distance', 1], freight: ['Truck rates', 1], wage: ['Wages', 1], rent: ['Rent', 1], speed: ['Truck speed', 1], delay_days: ['Extra days of stock', 0] };
// A shock that can stay away may strike; one that always comes is already in the figures.
const named = (shocks, lead) => (shocks.length ? [lead + list(shocks.map((s) => s.name))] : []);
const said = ([name, v]) => (name === 'delay_days' ? `${v} more days of stock` : `${EFFECT[name][0].toLowerCase()} ${v >= 1 ? '+' : '−'}${percent(Math.abs(v - 1))}`);

export default function fill(box, result) {
  const { kinds, sites, space_paid: paid } = result.calendar;
  const dated = kinds.every((k) => k.in);
  const top = Math.max(...kinds.map((k) => k.volume));
  if (dated) {
    box.append(el('div', { class: 'year', role: 'list', 'aria-label': 'Volume by month against an average month' }, MONTHS.map((name, m) => {
      const n = kinds.findIndex((k) => k.in.includes(m + 1));
      const kind = kinds[n];
      return el('div', { class: 'month', role: 'listitem' }, el('div', { class: 'well' }, el('div', { class: 'rise', style: { height: `${(100 * kind.volume) / top}%` } }, el('b', {}, percent(kind.volume)))), el('strong', {}, name), el('span', { class: 'small soft' }, kind.name));
    })), el('p', { class: 'small soft' }, 'Each column is that month\'s volume against an average month.'));
  }
  box.append(table([
    ['Kind of month', (k) => el('div', { class: 'wide' }, el('strong', {}, k.name), el('div', { class: 'small soft' }, k.in ? k.in.map((m) => MONTHS[m - 1]).join(', ') : many(k.months, 'month')), el('div', { class: 'small' }, k.story))],
    ['What changes', (k) => { const all = [...Object.entries(k.effects).filter(([n]) => n !== 'demand').map(said), ...named(k.shocks.filter((s) => s.level === 'off'), 'may strike: '), ...named(k.shocks.filter((s) => s.level !== 'off'), 'with ')].join('; '); return el('div', { class: 'wide small' }, all ? all[0].toUpperCase() + all.slice(1) : 'Nothing'); }],
    ['Volume', (k) => percent(k.volume), true],
    ...sites.map((name, j) => [`Space, ${name.split(', ')[0]}`, (k) => area(k.space[j]), true]),
    ...(kinds[0].tonnes ? [['Tonnes a month', (k) => count(k.tonnes.reduce((sum, v) => sum + v, 0)), true]] : []),
    ['Price a month', (k) => money(k.price), true],
  ], kinds),
  el('p', { class: 'small soft' }, paid === 'peak' ? 'Rent is paid all year for the space the busiest month needs.' : 'Rent is paid for the space each month uses.', ' Figures are for the answer at expected numbers.'));
}
