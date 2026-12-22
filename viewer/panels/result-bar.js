import { change, el, money, percent, put } from '../kit.js';
import { headlineOf } from '../view.js';

// Pinned to the top: the answer for the switch setting in force, and what it costs against staying as you are.
export default function fill(box, result, view) {
  const stat = (label, value, note) => el('div', { class: 'stat' }, el('span', {}, label), el('strong', {}, value), note ? el('span', {}, note) : null);
  view.watch((now) => {
    const { stay } = now;
    const moved = result.switches && !view.same(view.setting, view.expected);
    const other = moved && now.net.names.join() !== view.usual.net.names.join();
    put(box,
      el('div', { class: 'stat lead' }, el('span', {}, moved ? 'Answer at your settings' : 'Answer at expected numbers'),
        el('strong', {}, headlineOf(now), now.sales ? ` · ${percent(now.price / now.sales)} of sales` : '')),
      now.meets ? null : el('span', { class: 'pill warn' }, '▲ Misses a limit'),
      other ? el('span', { class: 'pill' }, 'Other than the main answer') : null,
      stat('Price a year', money(now.price), stay ? `${change(now.price - stay.price, money)} against staying` : null),
      now.km == null ? null : stat('Average distance', `${Math.round(now.km)} km`, stay ? `${Math.round(stay.km)} km if you stay` : null),
      now.coverage == null ? null : stat('Orders on time', percent(now.coverage), stay ? `${percent(stay.coverage)} if you stay` : null),
      el('div', { class: 'row push' },
        moved ? el('button', { type: 'button', class: 'second', onclick: () => view.all(view.expected) }, 'Back to expected') : null,
        result.switches ? el('button', { type: 'button', onclick: () => view.save?.() }, 'Save this case') : null));
  });
}
