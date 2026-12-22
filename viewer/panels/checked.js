import { el, many, count, table } from '../kit.js';

const GRADE = { A: ['measured figure'], B: ['figure from a trusted source', 'figures from trusted sources'], C: ['fair estimate'], D: ['rough guess', 'rough guesses'] };
const figure = (v) => (Number.isInteger(v) ? count(v) : new Intl.NumberFormat('en-IN', { maximumSignificantDigits: 6 }).format(v));

export default function fill(box, result) {
  const { human, ignored, grades } = result.checked;
  const left = Object.entries(grades).filter(([, n]) => n).map(([g, n]) => many(n, ...GRADE[g])).join(', ');
  box.append(el('p', { class: 'lead soft' }, `${human.length ? `A person replaced ${many(human.length, 'estimate')}.` : 'No estimate was replaced by a person.'} ${left ? `The other numbers: ${left}.` : ''}`));
  if (human.length) box.append(table([['Number', (h) => h.name], ['For', (h) => h.for], ['Real figure', (h) => figure(h.value), true], ['Estimate was', (h) => figure(h.estimate), true], ['Unit', (h) => h.unit]], human));
  if (ignored.length) box.append(el('h3', { style: { margin: '28px 0 8px' } }, 'Left out'), table([['Number', (h) => h.name], ['For', (h) => h.for], ['Leaving it out means', (h) => h.means]], ignored));
  if (result.notes.length) box.append(el('h3', { style: { margin: '28px 0 8px' } }, 'Worth a second look'), el('div', { class: 'stack' }, result.notes.map((n) => el('p', {}, n))));
}
