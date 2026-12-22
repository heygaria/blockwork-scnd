import { big, count, el, large } from '../kit.js';

export default function fill(box, result) {
  const { run } = result;
  const all = run.networks.by === 'all';
  const how = run.mode === 'every'
    ? `Every combination of ${run.tested.length} numbers and ${run.tested_disruptions.length} disruptions.`
    : `An even spread over ${run.tested.length} numbers and ${run.tested_disruptions.length} disruptions. Running every combination would take ${big(run.everything.scenarios)} scenarios.`;
  box.append(el('div', { class: 'stack' },
    el('p', {}, el('strong', {}, `${count(run.scenarios)} scenarios`), ` on ${count(run.networks.tested)} networks, which makes ${large(run.tests)} network tests and ${large(run.calculations)} function results.`),
    el('p', {}, how),
    el('p', {}, all ? 'Every network the brief allows was tested.' : `A solver picked the ${count(run.networks.tested)} strongest networks out of ${big(run.networks.possible)}.`),
    run.held?.length ? el('p', {}, `Held at their expected value because they barely move the answer: ${run.held.join(', ')}.`) : null,
    el('p', { class: 'soft' }, 'The locked file also holds every scenario, the engine, its C and JavaScript twins and the checked sheet. Unlock those with: scnd open <file> <new folder>')));
}
