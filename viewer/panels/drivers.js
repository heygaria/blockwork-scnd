import { bars, el, money, percent, put, table } from '../kit.js';

export default function fill(box, result, view) {
  const spot = el('div');
  box.append(spot);
  view.watch(() => put(spot, draw(result, result.drivers.filter((d) => d.swing > 0 && !(view.client && d.private)))));
}

function draw(result, rows) {
  if (!rows.length) return [el('p', {}, 'Every number is fixed, so nothing moves the price.')];
  const shown = rows.slice(0, 10);
  const middle = result.curve.find((c) => c.count === result.answer.count)?.price ?? result.answer.price;
  const [low, high] = [Math.min(middle, ...shown.map((d) => d.low)), Math.max(middle, ...shown.map((d) => d.high))];
  const flips = rows.filter((d) => d.flips).length;
  return [
    bars(shown.map((d) => ({ name: d.name, from: d.low, to: d.high, on: d.flips, mark: middle, value: `${money(d.low)} to ${money(d.high)}`, tip: `Swings the price by ${percent(d.swing)}` })), low, high),
    el('p', { class: 'soft', style: { marginTop: '20px' } }, flips ? 'Coloured bars also change which network is best. Check those numbers first.' : 'None of these changes which network is best.'),
    el('details', { style: { marginTop: '12px' } }, el('summary', {}, `All ${rows.length} inputs that move the price`),
      table([['Input', (d) => d.name], ['Kind', (d) => (d.kind === 'event' ? 'Disruption' : 'Number')], ['Lowest price', (d) => money(d.low), true], ['Highest price', (d) => money(d.high), true],
        ['Swing', (d) => percent(d.swing), true], ['Changes the winner', (d) => (d.flips ? 'Yes' : 'No')]], rows))];
}
