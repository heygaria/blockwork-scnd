import { el, figure, percent, segments, unitWords } from '../kit.js';

const words = (s) => s.levels.map((level) => (level.value == null ? level.words : figure(level.value, s.unit)));

export default function fill(box, result, view) {
  const { switches } = result.switches;
  const shelves = [...new Set(switches.map((s) => s.shelf))].sort((a, b) => (a === 'Margins') - (b === 'Margins'));
  const buttons = [];
  for (const shelf of shelves) {
    const mine = switches.map((s, k) => ({ ...s, k })).filter((s) => s.shelf === shelf);
    box.append(el('div', { class: `shelf${mine.every((s) => s.private) ? ' private' : ''}` }, el('h2', {}, shelf), mine.map((s) => {
      const spot = el('div');
      buttons[s.k] = () => spot.replaceChildren(segments(words(s), view.setting[s.k], (level) => view.set(s.k, level), s.name));
      return el('div', { class: `switch${s.private ? ' private' : ''}` },
        el('div', { class: 'ends' }, el('h3', {}, s.name), el('span', { class: `tag${s.flips ? ' strong' : ''}` }, s.flips ? 'Changes the network' : `Moves the price ${percent(s.swing)}`)),
        spot, s.story || unitWords(s.unit) ? el('p', { class: 'small' }, s.story || `${unitWords(s.unit)[0].toUpperCase()}${unitWords(s.unit).slice(1)}.`) : null,
        el('p', { class: 'small soft private' }, `Basis: ${s.source || 'none given'}. Grade ${s.grade}.`));
    })));
  }
  view.watch(() => buttons.forEach((draw) => draw()));
}
