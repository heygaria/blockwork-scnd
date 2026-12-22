import { count, el, money, percent, table } from '../kit.js';
import { headlineOf } from '../view.js';

// Only a name and the switch positions are kept, in this browser. The figures stay inside the locked file.
export default function fill(box, result, view) {
  const { switches, settings } = result.switches;
  const key = `scnd-cases:${result.engine.id}:${settings}:${result.run.scenarios}`;
  const read = () => { try { return JSON.parse(localStorage.getItem(key) ?? '[]').filter((c) => c.setting?.length === switches.length && c.setting.every((x, k) => x < switches[k].levels.length)); } catch { return []; } };
  let kept = read();
  const field = el('input', { id: 'case-name', maxlength: 60, placeholder: 'Name this case' });
  const spot = el('div', { class: 'stack' });
  const store = () => { try { localStorage.setItem(key, JSON.stringify(kept)); } catch { /* a private window keeps them until it closes */ } };
  const words = (setting) => switches.map((s, k) => (setting[k] === s.expected || (view.client && s.private) ? null : `${s.name}: ${s.levels[setting[k]].words.toLowerCase()}`)).filter(Boolean).join('; ') || 'Everything at expected';
  const paint = () => {
    const rows = [{ name: 'Expected', setting: view.expected, fixed: true }, ...kept].map((c) => ({ ...c, now: view.at(c.setting) }));
    spot.replaceChildren(table([
      ['Case', (c) => el('div', {}, el('strong', {}, c.name), el('div', { class: 'small soft' }, words(c.setting)))], ['Answer', (c) => headlineOf(c.now)], ['Price a year', (c) => money(c.now.price), true],
      ...(result.periods ? [['Against staying', (c) => money(c.now.price - c.now.stay.price), true]] : []), ...(view.now.sales ? [['Share of sales', (c) => percent(c.now.price / c.now.sales), true]] : []),
      ...(view.now.km == null ? [] : [['Average distance', (c) => `${count(c.now.km)} km`, true]]), ...(view.now.coverage == null ? [] : [['Orders on time', (c) => percent(c.now.coverage), true]]),
      ['', (c) => el('div', { class: 'row tools' }, el('button', { type: 'button', class: 'plain', onclick: () => view.all(c.setting) }, 'Show'), c.fixed ? null : el('button', { type: 'button', class: 'plain', onclick: () => { kept = kept.filter((x) => x.name !== c.name); store(); paint(); } }, 'Remove'))],
    ], rows));
  };
  const save = () => {
    const name = field.value.trim() || `Case ${kept.length + 1}`;
    kept = [...kept.filter((c) => c.name !== name), { name, setting: [...view.setting] }];
    field.value = '';
    store();
    paint();
  };
  view.save = () => { save(); view.open?.('saved'); };
  box.append(el('div', { class: 'row tools' }, el('label', { for: 'case-name', class: 'hush' }, 'Name this case'), field, el('button', { type: 'button', onclick: save }, 'Save the switches as they are'), el('button', { type: 'button', class: 'second', onclick: () => print() }, 'Print the report')), spot,
    el('p', { class: 'small soft tools' }, 'Cases stay in this browser on this computer. They hold the switch positions and no figures.'));
  view.watch(paint);
}
