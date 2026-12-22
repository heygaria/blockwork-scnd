import { gauge } from '../charts.js';
import { area, change, el, list, money, percent, put } from '../kit.js';
import { headlineOf } from '../view.js';

const card = (label, value, note, kind = '') => el('div', { class: `card ${kind}` }, el('span', { class: 'label' }, label), typeof value === 'string' ? el('strong', {}, value) : value, note ? el('span', { class: 'soft' }, note) : null);

export default function fill(box, result, view) {
  view.watch((now) => {
    const { stay, net } = now;
    const fresh = net.sites.map((s, k) => ({ ...s, k })).filter((s) => !s.today);
    const customers = result.places.map((p, k) => ({ ...p, slot: net.served_by[k] })).filter((p) => p.kind === 'customer');
    const mine = stay ? customers.filter((p) => fresh.some((s) => s.k === p.slot)) : customers;
    const share = mine.reduce((sum, p) => sum + p.tonnes, 0) / customers.reduce((sum, p) => sum + p.tonnes, 0);
    const names = mine.map((p) => p.name);
    const cost = Object.values(now.costs).reduce((sum, v) => sum + v, 0);
    put(box,
      card(`Goal: ${result.goal}`, el('strong', {}, el('mark', {}, headlineOf(now))),
        names.length ? `Serves ${names.length > 4 ? `${names.slice(0, 3).join(', ')} and ${names.length - 3} more` : list(names).replaceAll(';', ',')}. ${percent(share)} of the volume.` : 'No other network does better by this goal.', 'main'),
      stay?.km == null ? null : card('Distance cut', `${Math.round(stay.km - now.km)} km`, `A tonne travels ${Math.round(now.km)} km from its warehouse, down from ${Math.round(stay.km)} km`),
      stay && now.space_new != null ? card('New warehouse space', now.space_new > 0 ? area(now.space_new) : 'None', `${area(now.space)} in all, ${area(stay.space)} if you stay`) : card('Space', area(now.space), 'All warehouses together'),
      card(`Price a year${stay ? `, ${result.years.then}` : ''}`, money(now.price), stay ? `${change(now.price - stay.price, money)} against staying as you are` : `${money(result.answer.low)} to ${money(result.answer.high)} in 8 of 10 scenarios`),
      now.sales ? card(result.target ? `Against the ${percent(result.target)} target` : 'Share of sales', result.target
        ? el('div', { class: 'gauges' }, [['Total', now.price], now.prices.freight == null && (view.client || now.costs.freight == null) ? null : ['Freight', now.prices.freight ?? now.costs.freight]].filter(Boolean).map(([name, v]) => el('div', {},
          el('div', { class: 'ends' }, el('span', {}, name), el('b', {}, percent(v / now.sales))), gauge(v / now.sales, result.target, `${name}: ${percent(v / now.sales)} of sales against a target of ${percent(result.target)}`)))) : percent(now.price / now.sales), null) : null,
      cost > 0 ? card('Margin a year', money(now.price - cost), `${percent((now.price - cost) / now.price)} of the price`, 'private') : null,
      result.periods ? card(`${result.years.now}`, money(result.periods[0].price), `${list(result.periods[0].names)}${result.periods[0].share ? `, ${percent(result.periods[0].share)} of sales` : ''}`, cost > 0 ? 'client-only' : '') : null,
    );
  });
}
