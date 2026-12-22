import { el, limits, list, money, percent, table } from '../kit.js';

const NAME = { best: 'Best', expected: 'Expected', worst: 'Worst' };
const LEVEL = { off: 'off', good: 'good', mid: 'mid', worst: 'worst' };

export default function fill(box, result) {
  const last = (e) => {
    if (!e.best_network) return 'No network meets every limit in this ending.';
    if (e.same) return 'This network is still the best one.';
    return `${list(e.best_network.names)} would do better, at ${money(e.best_price)}.`;
  };
  box.append(table([
    ['Ending', (e) => el('strong', {}, NAME[e.label])],
    ['Price a year', (e) => money(e.price), true],
    ...(result.answer.coverage == null ? [] : [['Orders on time', (e) => percent(e.coverage), true]]),
    ['Limits', (e) => limits(e.meets_limits)],
    ['Disruptions', (e) => e.disruptions.filter((d) => d.level !== 'off').map((d) => `${d.name}: ${LEVEL[d.level]}`).join(', ') || 'None'],
    ['Would another network win?', last],
  ], result.endings));
}
