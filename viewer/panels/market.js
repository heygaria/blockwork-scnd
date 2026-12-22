import { el, figure, many, percent, table, unitWords } from '../kit.js';

const band = (low, high, unit) => (low === high ? figure(low, unit) : `${figure(low, unit)} to ${figure(high, unit)}`);

export default function fill(box, result) {
  const { rows, limit, flagged, open } = result.market;
  const show = (some) => table([
    ['Number', (r) => el('div', {}, el('strong', {}, r.name), el('div', { class: 'small soft' }, [r.for, unitWords(r.unit)].filter(Boolean).join(', ')))],
    ['Used here', (r) => el('div', {}, r.settled == null ? band(r.low, r.high, r.unit) : figure(r.settled, r.unit), el('div', { class: 'small soft' }, r.settled == null ? r.source : 'Settled by a person'))],
    ['Second source', (r) => el('div', {}, band(r.other_low, r.other_high, r.unit), el('div', { class: 'small soft' }, r.other_source))],
    ['Gap', (r) => `${r.gap > 0 ? '+' : '−'}${percent(Math.abs(r.gap))}`, true],
    ['', (r) => (r.settled != null ? el('span', { class: 'good flat' }, '✓ Settled') : r.flagged ? el('span', { class: 'bad flat' }, '▲ Settle this first') : el('span', { class: 'soft flat' }, 'Close enough'))],
  ], some);
  box.append(el('p', { class: 'lead soft' }, flagged ? `${many(flagged, 'number')} of ${rows.length} sit more than ${percent(limit)} from the second source. ${open ? `${open} still ${open === 1 ? 'waits' : 'wait'} for a person to settle.` : 'A person settled each one.'}` : `All ${rows.length} numbers sit within ${percent(limit)} of the second source.`));
  const far = rows.filter((r) => r.flagged);
  if (far.length) box.append(show(far));
  const near = rows.filter((r) => !r.flagged);
  if (near.length) box.append(el('details', { style: { marginTop: '20px' }, open: !far.length }, el('summary', {}, `${many(near.length, 'number')} close to the second source`), show(near)));
}
