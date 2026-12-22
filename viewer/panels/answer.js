import { el, limits, money, percent } from '../kit.js';
import { map } from '../map.js';

function headline(result) {
  const { answer, limits: asked } = result;
  const ok = answer.status === 'answer';
  const facts = [];
  if (answer.coverage != null && asked.promise) facts.push(`${percent(answer.coverage)} of orders arrive inside ${asked.promise.hours} hours.`);
  facts.push(`It stays inside every limit in ${percent(answer.passes)} of the scenarios, weighted by how likely each one is.`);
  facts.push(`Trucks: ${answer.truck_out} out, ${answer.truck_in} in.`);
  if (answer.setup) facts.push(`Setting it up costs ${money(answer.setup)} once.`);
  return el('div', { class: 'stack' },
    el('p', { class: 'soft' }, `Goal: ${result.goal}`),
    el('h1', {}, ok ? `Run ${answer.count} ${answer.count === 1 ? 'warehouse' : 'warehouses'}` : 'No network meets every limit'),
    ok ? null : el('p', {}, `The closest one has ${answer.count} ${answer.count === 1 ? 'warehouse' : 'warehouses'}. Relax a limit in the brief, or accept the miss.`),
    el('ul', {}, answer.names.map((name) => el('li', {}, name))),
    el('div', { class: 'facts' },
      el('div', {}, el('div', { class: 'price' }, `${money(answer.price)} a year`), el('p', { class: 'soft' }, `at expected numbers. 8 in 10 scenarios land between ${money(answer.low)} and ${money(answer.high)}.`)),
      el('div', { class: 'stack' }, el('p', {}, limits(ok), ok ? ' at expected numbers.' : '.'), facts.map((f) => el('p', {}, f))),
      result.sample ? el('p', { class: 'soft' }, 'This is sample data. Every number is invented.') : null));
}

export default async function fill(box, result) {
  const grid = el('div', { class: 'answer' }, headline(result));
  box.append(grid);
  const drawn = await map(result);
  grid.append(drawn.node);
}
