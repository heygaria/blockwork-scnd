import { el, limits, money, percent, table } from '../kit.js';

export default function fill(box, result) {
  const trucks = new Set(result.ranking.map((r) => `${r.truck_out}|${r.truck_in}`)).size > 1;
  box.append(table([
    ['Network', (r) => (r === result.ranking[0] ? el('strong', {}, r.names.join('; ')) : r.names.join('; '))],
    ...(trucks ? [['Trucks out, in', (r) => `${r.truck_out}, ${r.truck_in}`]] : []),
    ['Average price', (r) => money(r.average), true],
    ['8 in 10 scenarios', (r) => `${money(r.low)} to ${money(r.high)}`, true],
    ['Inside every limit', (r) => percent(r.passes), true],
    ['Best network in', (r) => percent(r.wins), true],
    ['At expected numbers', (r) => limits(r.meets_limits)],
  ], result.ranking));
}
