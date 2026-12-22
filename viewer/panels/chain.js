import { el, figure, unitWords } from '../kit.js';

export default function fill(box, result) {
  const sites = result.answer.names;
  const say = (v, x) => figure(v, x.unit);
  const value = (x) => (x.sites ? x.sites.map((v, k) => `${say(v, x)} (${sites[k]})`).join(', ') : x.how_many ? (x.from === x.to ? `${say(x.from, x)} for all ${x.how_many}` : `${say(x.from, x)} to ${say(x.to, x)}, ${x.how_many} values`) : say(x.value, x));
  const line = (x) => el('li', {}, el('span', { class: 'soft' }, `${x.name}: `), el('b', {}, value(x)), unitWords(x.unit) ? el('span', { class: 'soft' }, ` ${unitWords(x.unit)}`) : null);
  box.append(el('ol', { class: 'chain' }, result.chain.map((step) => el('li', {}, el('h3', {}, step.name), el('p', { class: 'soft' }, step.does),
    el('div', { class: 'flow' }, el('div', {}, el('h4', {}, 'Goes in'), el('ul', {}, step.in.map(line))), el('div', {}, el('h4', {}, 'Comes out'), el('ul', {}, step.out.map(line))))))));
}
