// Small tools every panel shares. Text always goes in as text, so nothing in a result can run as code.

export function el(tag, options = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(options)) {
    if (name === 'class') node.className = value;
    else if (name === 'style') Object.assign(node.style, value);
    else if (name.startsWith('on')) node.addEventListener(name.slice(2), value);
    else if (value === true) node.setAttribute(name, '');
    else if (value !== false && value != null) node.setAttribute(name, value);
  }
  node.append(...children.flat().filter((c) => c != null && c !== false));
  return node;
}

// Puts new children in place of the old, leaving out the ones that are missing.
export const put = (node, ...children) => node.replaceChildren(...children.flat().filter((c) => c != null && c !== false));

export function draw(tag, options = {}, ...children) {
  const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [name, value] of Object.entries(options)) node.setAttribute(name, value);
  node.append(...children);
  return node;
}

const whole = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 });

export function money(value) {
  if (value == null) return 'unknown';
  const size = Math.abs(value);
  const sign = value < 0 ? '−' : '';
  if (size >= 1e7) return `${sign}₹${(size / 1e7).toFixed(size >= 1e9 ? 0 : size >= 1e8 ? 1 : 2)} Cr`;
  if (size >= 1e5) return `${sign}₹${(size / 1e5).toFixed(1)} lakh`;
  return `${sign}₹${whole.format(size)}`;
}

export const count = (value) => (value == null ? 'unknown' : whole.format(value));

export function percent(value) {
  if (value == null) return 'unknown';
  const p = value * 100;
  if (p > 0 && p < 0.1) return 'under 0.1%';
  if (p < 100 && p > 99.9) return 'over 99.9%';
  return `${Number(p.toFixed(p >= 10 && Math.abs(p - Math.round(p)) < 0.05 ? 0 : 1))}%`;
}

// Space, in the unit the library's look asks for.
let square = 'm2';
export const measureIn = (unit) => { square = unit ?? 'm2'; };
export const area = (value) => (value == null ? 'unknown' : square === 'sqft' ? `${whole.format(value * 10.7639)} sq ft` : `${whole.format(value)} m²`);

// Money for one kilogram, from money for one tonne.
export const perKilo = (value) => (value == null ? 'unknown' : `₹${(value / 1000).toFixed(2)}`);

// A change against something, always with its sign.
export const change = (value, say) => (value == null ? '' : `${value > 0 ? '+' : value < 0 ? '−' : ''}${say(Math.abs(value))}`);

// A figure with its unit, as people write them: ₹1,200 a year, 35 m².
export function figure(value, unit = '') {
  if (value == null) return 'unknown';
  if (unit === 'share') return percent(value);
  const [size, sign] = [Math.abs(value), value < 0 ? '−' : ''];
  const digits = size >= 1000 ? whole.format(size) : String(Number(size.toPrecision(4)));
  return unit.startsWith('INR') ? `${sign}₹${digits}` : sign + digits;
}
export const unitWords = (unit = '') => (['share', 'times'].includes(unit) ? '' : unit.replace(/^INR ?/, '').replaceAll('m2', 'm²').replaceAll('m3', 'm³'));

// A row of choices with one pressed.
export function segments(choices, on, pick, label) {
  return el('div', { class: 'segments', role: 'group', 'aria-label': label }, choices.map((words, k) => el('button', { type: 'button', 'aria-pressed': String(k === on), onclick: () => pick(k) }, words)));
}

// A count of anything, with the grammar right: 1 hub, 3 hubs.
export const many = (n, one, more = `${one}s`) => `${count(n)} ${n === 1 ? one : more}`;

export function large(value) {
  if (value >= 1e7) return `${Number((value / 1e7).toPrecision(3)).toLocaleString('en-IN')} crore`;
  return value >= 1e6 ? `${Number((value / 1e5).toPrecision(3))} lakh` : whole.format(value);
}

export function big(text) {
  const digits = String(text);
  if (digits.length <= 12) return large(Number(digits));
  return `about ${Number(digits).toExponential(1).replace(/e\+(\d+)/, ' × 10^$1')}`;
}

export function limits(meets) {
  return meets ? el('span', { class: 'good flat' }, '✓ Inside every limit') : el('span', { class: 'bad flat' }, '✕ Misses a limit');
}

// columns: [heading, row => cell, isNumber]
export function table(columns, rows) {
  const cell = (tag, [heading, , number], content) => el(tag, { class: number ? 'number' : '', scope: tag === 'th' ? 'col' : null }, tag === 'th' ? heading : content);
  return el('div', { class: 'scroll' }, el('table', {},
    el('thead', {}, el('tr', {}, columns.map((c) => cell('th', c)))),
    el('tbody', {}, rows.map((row) => el('tr', {}, columns.map((c) => cell('td', c, c[1](row))))))));
}

// rows: { name, from, to, on, mark, value, tip }. Every bar shares one scale.
export function bars(rows, low, high) {
  const at = (x) => `${(100 * (x - low)) / (high - low || 1)}%`;
  const share = (a, b) => `${(100 * (b - a)) / (high - low || 1)}%`;
  return el('div', { class: 'bars', role: 'list' }, rows.map((r) => el('div', { class: 'line', role: 'listitem' },
    el('div', { class: 'name' }, r.name),
    el('div', { class: 'track', title: r.tip ?? '' },
      el('div', { class: `bar${r.on ? ' on' : ''}${r.mark == null ? '' : ' both'}`, style: { left: at(r.from), width: share(r.from, r.to) } }),
      r.mark == null ? null : el('div', { class: 'mark', style: { left: at(r.mark) } })),
    el('div', { class: 'value' }, r.value))));
}

export const list = (names) => (names.length < 2 ? names.join('') : `${names.slice(0, -1).join('; ')} and ${names.at(-1)}`);
