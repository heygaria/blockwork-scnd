import { el } from '../kit.js';

export default function fill(box, result) {
  box.append(el('div', { class: 'stack' }, result.said.map((s) => el('p', {}, s.sentence))));
}
