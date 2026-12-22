import { el, measureIn } from './kit.js';
import { CannotOpen, openResult } from './unlock.js';
import { openView } from './view.js';

const $ = (id) => document.getElementById(id);
const place = new URLSearchParams(location.search).get('open');
let file = null;

const has = (result, path) => path.split('.').reduce((spot, step) => (spot == null ? undefined : spot[step]), result) != null;

function choose(chosen) {
  file = chosen ?? null;
  $('name').textContent = file ? file.name ?? 'The result from the desk' : 'Drop a result file here, or choose one';
  $('go').disabled = !file;
  $('wrong').textContent = '';
  if (file) $('password').focus();
}

// A library can bring its own name, logo and colours. A look is made for paper, so it keeps the page light.
function dress(look = {}) {
  const page = document.documentElement;
  const wear = { accent: ['--accent', '--one'], on_accent: ['--on-accent'], mark: ['--mark'], ink: ['--ink'], new: ['--new'], two: ['--two'], three: ['--three'] };
  const any = Object.keys(wear).some((name) => look[name]);
  page.classList.toggle('dressed', any);
  for (const [name, spots] of Object.entries(wear)) for (const spot of spots) look[name] ? page.style.setProperty(spot, look[name]) : page.style.removeProperty(spot);
  $('logo').hidden = !look.logo;
  if (look.logo) { $('logo').src = look.logo; $('logo').alt = look.name ?? ''; }
  measureIn(look.area);
}

// Tabs, as a keyboard and a screen reader expect them: arrows move, and only the open one is in the way of Tab.
function tabs(view) {
  const all = [...$('shown').children];
  const open = (id, focus) => {
    const seen = all.filter((box) => !(view.client && box.classList.contains('private')));
    const now = seen.find((box) => box.id === id) ?? seen[0];
    for (const box of all) {
      const button = $(`tab-${box.id}`);
      box.classList.toggle('shut', box !== now);
      button.setAttribute('aria-selected', String(box === now));
      button.tabIndex = box === now ? 0 : -1;
      if (box === now && focus) button.focus();
    }
    view.tab = now.id;
  };
  $('tabs').onkeydown = (event) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
    if (!step) return;
    const seen = all.filter((box) => !(view.client && box.classList.contains('private')));
    open(seen[(seen.findIndex((box) => box.id === view.tab) + step + seen.length) % seen.length].id, true);
  };
  view.open = (id) => { open(id); $('tabs').scrollIntoView({ block: 'nearest' }); };
  view.watch(() => open(view.tab));
}

// Each panel is one brick: panels.json says where it goes and which parts of a result it needs, and its own file
// draws it. Panels that answer to the switches share one view.
async function show(result) {
  const panels = await (await fetch('panels.json')).json();
  const spots = { top: $('tools'), bar: $('bar'), cards: $('cards'), side: $('side'), tab: $('shown') };
  for (const id of ['bar', 'cards', 'side', 'tabs', 'shown', 'jump', 'panels']) $(id).replaceChildren();
  $('tools').replaceChildren($('close'));
  document.body.classList.remove('client');
  dress(result.look);
  const view = openView(result);
  $('door').hidden = true;
  for (const id of ['page', 'top', 'foot']) $(id).hidden = false;
  for (const panel of panels) {
    if (panel.unless && has(result, panel.unless)) continue;
    const lost = panel.needs.filter((path) => !has(result, path));
    if (lost.length && panel.optional) continue;
    const behind = !spots[panel.spot];
    const box = el(behind ? 'section' : 'div', { class: `${behind ? 'panel' : 'block'}${panel.private ? ' private' : ''}`, id: panel.id });
    if (panel.spot === 'tab') {
      box.setAttribute('role', 'tabpanel');
      box.setAttribute('aria-labelledby', `tab-${panel.id}`);
      $('tabs').append(el('button', { type: 'button', role: 'tab', id: `tab-${panel.id}`, 'aria-controls': panel.id, class: panel.private ? 'private' : '', onclick: () => view.open(panel.id) }, panel.title));
    }
    if (panel.spot === 'top') spots.top.prepend(box);
    else (spots[panel.spot] ?? $('panels')).append(box);
    if (lost.length) {
      box.append(el('h2', {}, panel.title), el('p', { class: 'bad' }, `This result has no ${lost.join(', ')}, which this panel needs. It was made by a different version.`));
      continue;
    }
    if (!panel.bare) box.append(el('h2', {}, panel.title));
    if (panel.lead) box.append(el('p', { class: 'lead' }, panel.lead));
    const { default: fill } = await import(`./panels/${panel.id}.js`);
    await fill(box, result, view);
    if (behind) $('jump').append(el('a', { href: `#${panel.id}`, class: panel.private ? 'private' : '' }, panel.title));
  }
  const live = $('shown').children.length > 0;
  $('work').hidden = !live;
  $('work').classList.toggle('alone', !$('side').children.length);
  $('bar').hidden = !$('bar').children.length || !live;
  $('cards').hidden = !live;
  $('behind').hidden = !live;
  $('jump').hidden = false;
  if (live) tabs(view);
  $('title').textContent = result.title;
  document.title = result.title;
  $('foot').textContent = `${result.sample ? 'Sample data: every number here is invented. ' : ''}Engine ${result.engine.id}. This page unlocked the file on this machine and sent nothing anywhere.`;
  scrollTo(0, 0);
}

$('file').addEventListener('change', (event) => choose(event.target.files[0]));
for (const [name, over] of [['dragover', true], ['dragleave', false], ['drop', false]]) {
  $('drop').addEventListener(name, (event) => {
    event.preventDefault();
    $('drop').classList.toggle('over', over);
    if (name === 'drop') choose(event.dataTransfer.files[0]);
  });
}
$('form').addEventListener('submit', async (event) => {
  event.preventDefault();
  if (!file) return;
  $('go').disabled = true;
  $('go').textContent = 'Unlocking';
  $('wrong').textContent = '';
  try {
    await show(await openResult(file, $('password').value));
    $('password').value = '';
  } catch (error) {
    if (!(error instanceof CannotOpen)) console.error(error);
    for (const id of ['page', 'top', 'bar', 'foot']) $(id).hidden = true;
    $('door').hidden = false;
    $('wrong').textContent = error instanceof CannotOpen ? error.message : 'This file could not be shown. It may come from a different version.';
    $('password').select();
  }
  $('go').disabled = false;
  $('go').textContent = 'Unlock';
});
$('close').addEventListener('click', () => location.replace(location.pathname));

// The desk can hand a result over from its own address, and only from there.
if (place?.startsWith('/api/case/')) {
  const reply = await fetch(place);
  if (reply.ok) {
    const name = reply.headers.get('Content-Disposition')?.match(/filename="([^"]+)"/)?.[1] ?? 'result.scnd.zip';
    choose(new File([await reply.blob()], name));
  } else {
    $('wrong').textContent = 'The desk did not hand over that result. Sign in there first, or choose the file here.';
  }
}
