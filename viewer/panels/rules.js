import { gauge } from '../charts.js';
import { el, list, money, percent, table } from '../kit.js';

export default function fill(box, result) {
  const { rule_test: test, rules } = result;
  if (test) {
    const say = (v) => (test.unit === 'share' ? percent(v) : String(Number(v.toPrecision(3))));
    const best = test.rows[0];
    const fresh = (names) => list(names.filter((n) => !(result.periods?.[1]?.names ?? []).includes(n))) || list(names);
    box.append(el('div', { class: 'two' },
      el('div', { class: 'stack' }, el('h3', {}, test.measure), el('p', { class: 'big' }, say(best.value)), el('p', { class: 'soft' }, `with ${fresh(best.names)}, the furthest any network gets`),
        gauge(Math.max(best.value, 0), test.need, `${say(best.value)} against a test of ${say(test.need)}`, true),
        el('p', {}, best.passes ? el('span', { class: 'pill fine' }, `✓ Passes the ${say(test.need)} test`) : el('span', { class: 'pill warn' }, `▲ Below the ${say(test.need)} test`)),
        el('p', { class: 'small soft' }, `${test.passing} of ${test.tested} networks pass.`, test.budget_line ? ` The budget line sits at ${money(test.budget_line)} a year.` : '')),
      el('div', { class: 'stack' }, el('h3', {}, 'If the test were easier'), table([
        ['Test', (s) => el('strong', {}, say(s.need))], ['Networks that pass', (s) => String(s.pass), true], ['Cheapest of them', (s) => (s.cheapest ? fresh(s.cheapest) : 'None, so stay as you are')],
      ], test.steps))),
    el('h3', { style: { margin: '32px 0 8px' } }, 'Every network against the test'), table([
      ['Network', (r) => fresh(r.names)], [test.measure, (r) => say(r.value), true], ['Test', (r) => (r.passes ? el('span', { class: 'good flat' }, '✓ Passes') : el('span', { class: 'bad flat' }, '✕ Falls short'))],
      ['Price a year', (r) => money(r.price), true], ['Average distance', (r) => (r.km == null ? '' : `${Math.round(r.km)} km`), true], ['Within every limit', (r) => (r.allowed ? 'Yes' : 'No')],
    ], test.rows));
  }
  box.append(el('h3', { style: { margin: test ? '32px 0 8px' : '0 0 8px' } }, 'What each rule would choose'), table([
    ['Rule', (r) => el('div', {}, el('strong', {}, r.words[0].toUpperCase() + r.words.slice(1)), r.used ? el('div', { class: 'small soft' }, 'The rule in this brief') : null)],
    ['It chooses', (r) => (r.names ? (r.stays ? 'Stay as you are' : list(r.names)) : 'Nothing passes')], ['Same as the answer', (r) => (r.names == null ? '' : r.used || r.same ? 'Yes' : el('strong', {}, 'No')) ],
    ['Price a year', (r) => (r.names ? money(r.price) : ''), true], ['Average distance', (r) => (r.km == null ? '' : `${Math.round(r.km)} km`), true],
    ...(result.answer.coverage == null ? [] : [['Orders on time', (r) => (r.names ? percent(r.coverage) : ''), true]]),
  ], rules), el('p', { class: 'small soft', style: { marginTop: '12px' } }, 'The same engine and the same expected numbers. Only the rule for picking the best network changes.'));
}
