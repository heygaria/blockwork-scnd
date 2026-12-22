import { el, percent, table } from '../kit.js';

const SET = { test: 'Every level tested', off: 'Held off', good: 'Held at good', mid: 'Held at mid', worst: 'Held at worst' };

export default function fill(box, result) {
  if (!result.disruptions.length) return box.append(el('p', {}, 'This run looked at no disruptions.'));
  box.append(table([
    ['Disruption', (d) => el('div', {}, el('strong', {}, d.name), el('div', { class: 'soft' }, d.story))],
    ['Setting', (d) => SET[d.setting] ?? d.setting],
    ['Off', (d) => percent(d.likelihood.off), true], ['Good', (d) => percent(d.likelihood.good), true], ['Mid', (d) => percent(d.likelihood.mid), true], ['Worst', (d) => percent(d.likelihood.worst), true],
    ['Source', (d) => el('div', {}, d.source, el('div', { class: 'soft' }, `Grade ${d.grade}`))],
  ], result.disruptions));
  return undefined;
}
