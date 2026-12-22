import { bars, el, limits, money, percent, table } from '../kit.js';

const NAME = { freight: 'Freight', rent: 'Rent', handling: 'People and machines', fixed: 'Keeping sites open', entry: 'City entry charges' };

export default function fill(box, result) {
  const parts = Object.entries(result.answer.parts).filter(([, v]) => v != null);
  const total = parts.reduce((sum, [, v]) => sum + v, 0);
  const top = Math.max(...result.curve.map((c) => c.price));
  box.append(el('div', { class: 'two' },
    el('div', { class: 'stack' }, el('h3', {}, 'Where it goes, before margin'),
      bars(parts.map(([name, v]) => ({ name: NAME[name] ?? name, from: 0, to: v, on: true, value: `${money(v)}, ${percent(v / total)}` })), 0, Math.max(...parts.map(([, v]) => v)))),
    el('div', { class: 'stack' }, el('h3', {}, 'Yearly price by number of warehouses'),
      bars(result.curve.map((c) => ({ name: `${c.count}`, from: 0, to: c.price, on: c.count === result.answer.count, value: money(c.price) })), 0, top))),
  el('details', { style: { marginTop: '28px' } }, el('summary', {}, 'The figures behind both charts'),
    table([
      ['Warehouses', (c) => String(c.count)],
      ['Price a year', (c) => money(c.price), true],
      ...parts.map(([name]) => [NAME[name] ?? name, (c) => money(c.parts[name]), true]),
      ...(result.answer.coverage == null ? [] : [['Orders on time', (c) => percent(c.coverage), true]]),
      ['Limits', (c) => limits(c.meets_limits)],
    ], result.curve)));
}
