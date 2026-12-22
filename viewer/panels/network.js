import { count, el, money, percent, put, table } from '../kit.js';
import { map } from '../map.js';

const tile = (label, value, note) => el('div', { class: 'card quiet' }, el('span', { class: 'label' }, label), el('strong', {}, value), note ? el('span', { class: 'soft' }, note) : null);
const km = (v) => (v == null ? '' : v.toFixed(v < 100 ? 1 : 0));

export default async function fill(box, result, view) {
  const others = [...new Map((result.switches?.networks ?? []).flatMap((n) => n.sites).map((s) => [s.id, s])).values()];
  const drawn = await map(result, view.now.net, others);
  const tiles = el('div', { class: 'cards four' });
  const towns = el('div', { class: 'towns' });
  box.append(tiles, el('div', { class: 'mapped' }, drawn.node, towns));
  let last = view.now.net;
  view.watch((now) => {
    const { stay, net } = now;
    if (net !== last) drawn.show(net);
    last = net;
    const before = result.switches?.today;
    const rows = result.places.map((p, k) => ({ ...p, slot: net.sites[net.served_by[k]], was: before?.km[k], is: net.km[k] })).filter((p) => p.kind === 'customer');
    const moved = (p) => before && !p.slot.today;
    const through = rows.filter(moved).reduce((sum, p) => sum + p.tonnes, 0);
    const whole = rows.reduce((sum, p) => sum + p.tonnes, 0);
    const grown = now.tonnes / whole;
    put(tiles,
      stay ? tile('Through a new warehouse', `${count((through * grown) / 12)} t a month`, `${percent(through / whole)} of ${count(now.tonnes / 12)} t`) : tile('Volume', `${count(now.tonnes / 12)} t a month`),
      stay?.km != null ? tile('Tonne-km saved', `${count(((stay.km - now.km) * now.tonnes) / 12)} a month`, 'Distance cut × tonnes') : null,
      now.coverage == null ? null : tile('Orders on time', percent(now.coverage), stay ? `${percent(stay.coverage)} if you stay` : null),
      stay?.freight_out ? tile('Freight to customers', `${percent(Math.abs(stay.freight_out - now.freight_out) / stay.freight_out)} ${now.freight_out <= stay.freight_out ? 'saved' : 'more'}`, view.client ? null : `${money(stay.freight_out)} to ${money(now.freight_out)}`) : null);
    rows.sort((a, b) => Number(moved(b)) - Number(moved(a)) || b.tonnes - a.tonnes);
    const shown = table([
      ['Town', (p) => p.name], ['T a month', (p) => count((p.tonnes * grown) / 12), true], ['Warehouse', (p) => p.slot.name],
      ...(before ? [['Km today', (p) => km(p.was), true]] : []), ...(net.km.length ? [['Km now', (p) => km(p.is), true]] : []), ...(before ? [['Km saved', (p) => (p.was - p.is > 0.05 ? km(p.was - p.is) : ''), true]] : []),
    ], rows);
    shown.querySelectorAll('tbody tr').forEach((tr, k) => tr.classList.toggle('new', Boolean(moved(rows[k]))));
    towns.replaceChildren(shown);
  });
}
