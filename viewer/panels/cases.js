import { el, segments } from '../kit.js';

const ENDS = [['Best', 'good', 'Every switch at the end that helps the goal.'], ['Expected', 'expected', 'Every switch at its expected level.'], ['Worst', 'bad', 'Every switch at the end that hurts the goal.']];

export default function fill(box, result, view) {
  const { switches, held, settings } = result.switches;
  const ends = ENDS.map(([, side]) => switches.map((s) => s[side]));
  view.watch(() => {
    const on = ends.findIndex((setting) => view.same(setting, view.setting));
    box.replaceChildren(el('h2', {}, 'Case'), segments(ENDS.map(([name]) => name), on, (k) => view.all(ends[k]), 'Case'),
      el('p', { class: 'small soft' }, on < 0 ? 'Your own mix of the switches below.' : ENDS[on][2],
        held > 0 ? ` ${held} smaller inputs stay at expected.` : '', ` All ${settings.toLocaleString('en-IN')} settings were run before this page opened.`));
  });
}
