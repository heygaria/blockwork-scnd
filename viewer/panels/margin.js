import { el, money, percent, table } from '../kit.js';

const NAME = { freight: 'Freight', rent: 'Rent', handling: 'People and machines', fixed: 'Keeping sites open', entry: 'City entry charges' };
const END = { best: 'Everything goes well', expected: 'As expected', worst: 'Everything goes badly' };

export default function fill(box, result) {
  const { ends } = result.margin;
  const now = ends.find((e) => e.label === 'expected');
  const lines = now.lines.map((l) => ({ ...l, name: NAME[l.part] ?? l.part }));
  const total = { name: 'Total', cost: now.cost, price: now.price };
  const left = (l) => (!l.price ? '' : `${money(l.price - l.cost)}, ${percent((l.price - l.cost) / l.price)}`);
  box.append(el('div', { class: 'two' },
    el('div', { class: 'stack' }, el('h3', {}, 'Each part, at expected numbers'), table([
      ['Part', (l) => (l === total ? el('strong', {}, l.name) : l.name)], ['Cost a year', (l) => money(l.cost), true],
      ...(now.by_part ? [['Client pays', (l) => money(l.price), true], ['Left over, share of price', left, true]] : [['Client pays', (l) => (l === total ? money(l.price) : ''), true], ['Left over, share of price', (l) => (l === total ? left(l) : ''), true]]),
    ], [...lines, total])),
    el('div', { class: 'stack' }, el('h3', {}, 'When the year turns out differently'), table([
      ['Year', (e) => END[e.label]], ['Cost', (e) => money(e.cost), true], ['Price', (e) => money(e.price), true], ['Margin', (e) => money(e.margin), true], ['Of price', (e) => percent(e.share), true],
    ], ends), el('p', { class: 'small soft' }, 'Here the price moves with the cost. With a fixed price agreed at expected numbers, a bad year leaves ',
      el('strong', { class: now.price - ends.at(-1).cost < 0 ? 'bad' : '' }, money(now.price - ends.at(-1).cost)), '.'))));
}
