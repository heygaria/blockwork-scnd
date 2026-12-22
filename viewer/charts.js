// Columns for a few things side by side. Every column carries its number, so the chart needs no axis of its own.
import { el } from './kit.js';

export const legend = (series) => el('div', { class: 'legend' }, series.map((s) => el('span', {}, el('i', { class: s.ink }), s.name)));

// columns: [{ name, note, parts: [{ name, value, ink }], total, faded }], line: { value, name }
export function columns(rows, say, { line, height = 168 } = {}) {
  const top = Math.max(line?.value ?? 0, ...rows.map((r) => r.total)) * 1.02 || 1;
  const plot = el('div', { class: 'plot', style: { height: `${height}px` } },
    line ? el('div', { class: 'target', style: { bottom: `${(100 * line.value) / top}%` } }) : null,
    rows.map((r) => el('div', { class: 'slot' },
      el('div', { class: `column${r.faded ? ' faded' : ''}`, tabindex: 0, role: 'img', style: { height: `${(100 * r.total) / top}%` },
        'aria-label': `${r.name}: ${say(r.total)}${r.parts.length > 1 ? `. ${r.parts.map((p) => `${p.name} ${say(p.value)}`).join(', ')}` : ''}` },
        el('b', {}, say(r.total)),
        [...r.parts].reverse().filter((p) => p.value > 0).map((p) => el('div', { class: `part ${p.ink}`, style: { flexGrow: (100 * p.value) / r.total } })),
        el('div', { class: 'tip', 'aria-hidden': 'true' }, el('strong', {}, r.name), (r.parts.length > 1 ? r.parts : [{ name: 'Total', value: r.total }]).map((p) => el('div', {}, `${p.name}: ${say(p.value)}`)))))));
  return el('div', { class: 'chart' }, plot, el('div', { class: 'feet' }, rows.map((r) => el('div', {}, el('strong', {}, r.name), r.note ? el('div', { class: 'soft' }, r.note) : null))));
}

// A filled bar with a mark at the target. A budget is good below its mark, a test is good above it.
export function gauge(value, target, words, above = false) {
  const top = Math.max(value, target) * 1.15 || 1;
  return el('div', { class: 'gauge', role: 'img', 'aria-label': words }, el('div', { class: `fill${value !== target && value > target !== above ? ' over' : ''}`, style: { width: `${(100 * value) / top}%` } }), el('div', { class: 'need', style: { left: `${(100 * target) / top}%` } }));
}
