import { count, el, money, percent, table } from '../kit.js';

export default function fill(box, result) {
  const { menu_value: value, menu_count: n, menu_price: price, menu_coverage: cover } = result.report;
  const rows = [
    ['Share of orders on time', percent], ['Hours promised', (v) => `${count(v)} hours`], ['Budget', money],
  ].map(([name, say], k) => ({ name, k, say })).filter(({ k }) => n[k] > 0);
  if (!rows.length) return box.append(el('p', {}, 'Relaxing a limit changes nothing within the range tested.'));
  box.append(table([
    ['Limit', (r) => r.name], ['Relax it to', (r) => r.say(value[r.k]), true], ['Warehouses then', (r) => count(n[r.k]), true],
    ['Price a year then', (r) => money(price[r.k]), true], ['Orders on time then', (r) => percent(cover[r.k]), true],
  ], rows));
  return undefined;
}
