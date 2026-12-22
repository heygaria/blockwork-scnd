import { el, table } from '../kit.js';

const STAGE = { tool: 'Called by others', place: 'Before places are chosen', refine: 'After a first pass', network: 'Every scenario and network', answer: 'Across warehouse counts', report: 'Explaining the answer' };

export default function fill(box, result) {
  const { engine } = result;
  const twins = engine.functions.filter((f) => f.twin).length;
  box.append(...[el('p', { class: 'lead' }, `${engine.id} runs ${engine.functions.length} functions. ${twins} of them have a second version in C or JavaScript that must agree with the Python.`),
    engine.choices.length ? table([['Choice this engine made', (c) => c.name]], engine.choices) : null,
    el('details', { style: { marginTop: '20px' } }, el('summary', {}, 'Every function, in the order they run'),
      table([['Function', (f) => el('div', {}, el('strong', {}, f.name), el('div', { class: 'soft' }, f.does))], ['ID', (f) => f.id], ['Runs', (f) => STAGE[f.stage] ?? f.stage]], engine.functions))].filter(Boolean));
}
