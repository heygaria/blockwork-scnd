import { area, count, el, table } from '../kit.js';

export default function fill(box, result) {
  const { sites } = result.answer;
  const columns = [['Warehouse', (s) => el('strong', {}, s.name)], ['Region', (s) => s.region || '']];
  if (sites[0].area != null) columns.push(['Space', (s) => area(s.area), true]);
  if (sites[0].area_low != null) columns.push(['Likely range', (s) => `${area(s.area_low)} to ${area(s.area_high)}`, true]);
  if (sites[0].tonnes != null) columns.push(['Tonnes a year', (s) => count(s.tonnes), true]);
  columns.push(['Customers', (s) => count(s.customers), true]);
  box.append(table(columns, sites),
    el('details', { style: { marginTop: '20px' } }, el('summary', {}, 'Who serves whom'),
      table([['Place', (p) => p.name], ['Kind', (p) => (p.kind === 'customer' ? 'Customer' : 'Source')], ['Warehouse', (p) => sites[p.site].name]], result.places)));
}
