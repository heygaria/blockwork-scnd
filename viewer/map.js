// The map: land, places, warehouses and who serves whom. It can swap one network for another and stay where it is.
import { area, count, draw, el, list } from './kit.js';

const SQUASH = Math.cos((22 * Math.PI) / 180); // a degree east is shorter than a degree north in India
const X = (lon) => lon * SQUASH * 100;
const Y = (lat) => -lat * 100;
const path = (ring) => `M${ring.map(([lon, lat]) => `${X(lon).toFixed(1)} ${Y(lat).toFixed(1)}`).join('L')}Z`;

// places: { name, kind, lat, lon, tonnes }. A network: { sites: [{ name, lat, lon, today }], served_by: [slot of each place] }.
export async function map(result, first = null, others = []) {
  const shapes = await (await fetch(new URL('./map.json', import.meta.url))).json();
  const { places } = result;
  let net = first ?? { sites: result.answer.sites, served_by: places.map((p) => p.site) };
  const compared = net.sites.some((s) => s.today); // today's warehouses and new ones then wear two colours
  const most = Math.max(...places.filter((p) => p.kind === 'customer').map((p) => p.tonnes ?? 0), 0);
  const box = el('div', { class: 'map' });
  const svg = draw('svg', { role: 'img' });
  const land = draw('g');
  const areas = (rings, fill, stroke, width) => land.append(draw('path', { d: rings.map(path).join(''), fill: `var(${fill})`, stroke: `var(${stroke})`, 'stroke-width': width, 'vector-effect': 'non-scaling-stroke', 'stroke-linejoin': 'round' }));
  areas(shapes.land, '--land', '--border', 1);
  areas(shapes.india, '--home', '--border', 1);
  land.append(draw('path', { d: shapes.states.map(path).join(''), fill: 'none', stroke: 'var(--border)', 'stroke-width': 1, 'vector-effect': 'non-scaling-stroke' }));
  const spots = draw('g');
  const lines = draw('g', { 'stroke-opacity': 0.45, 'stroke-width': 1.25, fill: 'none' });
  const dots = draw('g');
  const labels = draw('g', { 'font-weight': 600 });
  svg.append(land, spots, lines, dots, labels);
  const tip = el('div', { class: 'tip', hidden: true });
  let round = [];
  let names = [];
  const ink = (site) => (compared && !site.today ? 'var(--new)' : 'var(--accent)');

  const point = (shape, at, size, attributes, words) => {
    const node = draw(shape, attributes);
    const hit = draw('circle', { cx: X(at.lon), cy: Y(at.lat), fill: 'transparent' });
    const tell = () => {
      const [a, b] = [svg.getBoundingClientRect(), hit.getBoundingClientRect()];
      tip.textContent = words;
      tip.hidden = false;
      const left = Math.min(Math.max(8, b.left + b.width / 2 - a.left - tip.offsetWidth / 2), a.width - tip.offsetWidth - 8);
      Object.assign(tip.style, { left: `${left}px`, top: `${Math.max(8, b.top - a.top - tip.offsetHeight - 2)}px` });
    };
    hit.addEventListener('pointerenter', tell);
    hit.addEventListener('pointerleave', () => { tip.hidden = true; });
    dots.append(node, hit);
    round.push((unit) => {
      hit.setAttribute('r', 14 * unit);
      const r = size * unit;
      if (shape === 'circle') for (const [k, v] of [['cx', X(at.lon)], ['cy', Y(at.lat)], ['r', r]]) node.setAttribute(k, v);
      else if (shape === 'rect') for (const [k, v] of [['x', X(at.lon) - r], ['y', Y(at.lat) - r], ['width', 2 * r], ['height', 2 * r], ['rx', 2 * unit]]) node.setAttribute(k, v);
      else node.setAttribute('d', `M${X(at.lon)} ${Y(at.lat) - r}l${r} ${r}l${-r} ${r}l${-r} ${-r}Z`);
      node.setAttribute('stroke-width', 2 * unit);
    });
  };
  function paint() {
    const { sites, served_by: served } = net;
    svg.setAttribute('aria-label', `Map of ${list(sites.map((s) => s.name))} and the ${places.length} places they serve`);
    for (const group of [spots, lines, dots, labels]) group.replaceChildren();
    round = [];
    tip.hidden = true;
    places.forEach((p, k) => {
      const site = sites[served[k]];
      const source = p.kind !== 'customer';
      lines.append(draw('line', { x1: X(p.lon), y1: Y(p.lat), x2: X(site.lon), y2: Y(site.lat), stroke: source ? 'var(--soft)' : ink(site), 'vector-effect': 'non-scaling-stroke', ...(source ? { 'stroke-dasharray': '4 4' } : {}) }));
    });
    for (const o of others.filter((h) => !sites.some((s) => s.id === h.id))) point('circle', o, 2.5, { fill: 'var(--quiet)', stroke: 'var(--home)' }, `${o.name}, a place that was considered`);
    places.forEach((p, k) => {
      const customer = p.kind === 'customer';
      const site = sites[served[k]];
      const size = !customer ? 6 : compared && most ? 3.5 + 6.5 * Math.sqrt((p.tonnes ?? 0) / most) : 4;
      point(customer ? 'circle' : 'path', p, size, { fill: !customer ? 'var(--ink)' : compared ? ink(site) : 'var(--soft)', stroke: 'var(--home)' },
        customer ? `${p.name}, served by ${site.name}${p.tonnes ? `: ${count(p.tonnes / 12)} tonnes a month` : ''}` : `${p.name}, a source. Nearest warehouse: ${site.name}`);
    });
    for (const s of sites) {
      if (compared && !s.today) {
        const halo = draw('circle', { cx: X(s.lon), cy: Y(s.lat), fill: 'var(--mark)' });
        spots.append(halo);
        round.push((unit) => halo.setAttribute('r', 15 * unit));
      }
      const customers = places.filter((p, k) => p.kind === 'customer' && sites[served[k]] === s).length;
      point('rect', s, 7, { fill: ink(s), stroke: 'var(--paper)' }, `${s.name}. Serves ${customers} customers${s.area ? ` from about ${area(s.area)}` : ''}`);
    }
    names = sites.map((s) => {
      const text = draw('text', { fill: 'var(--ink)', stroke: 'var(--home)', 'paint-order': 'stroke', 'stroke-linejoin': 'round' }, s.name);
      labels.append(text);
      return text;
    });
  }
  paint();

  // Start on the places themselves, with room around them.
  const xs = [...places, ...net.sites].map((p) => X(p.lon));
  const ys = [...places, ...net.sites].map((p) => Y(p.lat));
  const span = Math.max(Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys), 150);
  const fit = () => ({ x: (Math.min(...xs) + Math.max(...xs)) / 2, y: (Math.min(...ys) + Math.max(...ys)) / 2, size: span * 1.18 });
  let view = fit();

  function place() {
    const { width, height } = svg.getBoundingClientRect();
    if (!width) return;
    const unit = view.size / Math.min(width, height);
    svg.setAttribute('viewBox', `${view.x - (width * unit) / 2} ${view.y - (height * unit) / 2} ${width * unit} ${height * unit}`);
    round.forEach((set) => set(unit));
    const edge = { left: view.x - (width * unit) / 2, right: view.x + (width * unit) / 2 };
    const { sites } = net;
    const taken = [...places, ...sites].map((p) => ({ x: X(p.lon) - 5 * unit, y: Y(p.lat) - 5 * unit, w: 10 * unit, h: 10 * unit }));
    names.forEach((text, k) => {
      const [sx, sy] = [X(sites[k].lon), Y(sites[k].lat)];
      text.setAttribute('font-size', 13 * unit);
      text.setAttribute('stroke-width', 4 * unit);
      const w = text.getComputedTextLength();
      const h = 15 * unit;
      const tries = [[12 * unit, 4.5 * unit], [-w - 12 * unit, 4.5 * unit], [-w / 2, -13 * unit], [-w / 2, 22 * unit], [12 * unit, -10 * unit], [12 * unit, 19 * unit], [-w - 12 * unit, -10 * unit], [-w - 12 * unit, 19 * unit]];
      const clash = ([dx, dy]) => taken.reduce((sum, t) => {
        const over = Math.max(0, Math.min(sx + dx + w, t.x + t.w) - Math.max(sx + dx, t.x)) * Math.max(0, Math.min(sy + dy + 3 * unit, t.y + t.h) - Math.max(sy + dy - h + 3 * unit, t.y));
        return sum + over * (t.label ? 20 : 1);
      }, 1e4 * unit * (Math.max(0, sx + dx + w + 8 * unit - edge.right) + Math.max(0, edge.left + 8 * unit - sx - dx)));
      const best = tries.map((t, order) => [clash(t) + order * 0.01 * unit * unit, t]).sort((a, b) => a[0] - b[0])[0][1];
      text.setAttribute('x', sx + best[0]);
      text.setAttribute('y', sy + best[1]);
      taken.push({ x: sx + best[0], y: sy + best[1] - h + 3 * unit, w, h, label: true });
    });
  }
  const zoom = (by) => { view.size = Math.min(3600, Math.max(40, view.size * by)); place(); };
  let from = null;
  svg.addEventListener('pointerdown', (e) => { from = { x: e.clientX, y: e.clientY, vx: view.x, vy: view.y }; svg.setPointerCapture(e.pointerId); svg.classList.add('moving'); tip.hidden = true; });
  svg.addEventListener('pointermove', (e) => {
    if (!from) return;
    const { width, height } = svg.getBoundingClientRect();
    const unit = view.size / Math.min(width, height);
    view.x = from.vx - (e.clientX - from.x) * unit;
    view.y = from.vy - (e.clientY - from.y) * unit;
    place();
  });
  for (const name of ['pointerup', 'pointercancel']) svg.addEventListener(name, () => { from = null; svg.classList.remove('moving'); });
  new ResizeObserver(place).observe(svg);

  const key = (shape, words) => el('span', {}, draw('svg', { viewBox: '0 0 12 12' }, shape), words);
  box.append(svg, tip,
    el('div', { class: 'tools' },
      el('button', { class: 'second', type: 'button', 'aria-label': 'Zoom in', onclick: () => zoom(0.7) }, '+'),
      el('button', { class: 'second', type: 'button', 'aria-label': 'Zoom out', onclick: () => zoom(1 / 0.7) }, '−'),
      el('button', { class: 'second', type: 'button', 'aria-label': 'Show every place', onclick: () => { view = fit(); place(); } }, '⤢')),
    el('div', { class: 'key', 'aria-hidden': 'true' },
      key(draw('rect', { x: 1, y: 1, width: 10, height: 10, rx: 2, fill: 'var(--accent)' }), compared ? 'Today' : 'Warehouse'),
      compared ? key(draw('rect', { x: 1, y: 1, width: 10, height: 10, rx: 2, fill: 'var(--new)' }), 'New') : null,
      key(draw('circle', { cx: 6, cy: 6, r: 4, fill: 'var(--soft)' }), compared ? 'Town, by tonnes' : 'Customer'),
      places.some((p) => p.kind !== 'customer') ? key(draw('path', { d: 'M6 0l6 6l-6 6l-6 -6Z', fill: 'var(--ink)' }), 'Source') : null));
  return { node: el('div', { class: 'stack' }, box, el('p', { class: 'small soft' }, shapes.credit)), show: (next) => { net = next; paint(); place(); } };
}

