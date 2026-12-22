import { el } from './kit.js';
import { CannotOpen, openResult } from './unlock.js';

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

// Each panel is one brick: panels.json says which parts of a result it needs, and its own file draws it.
async function show(result) {
  const panels = await (await fetch('panels.json')).json();
  const page = $('panels');
  page.replaceChildren();
  $('jump').replaceChildren();
  for (const panel of panels) {
    const lost = panel.needs.filter((path) => !has(result, path));
    if (lost.length && panel.optional) continue;
    const box = el('section', { class: 'panel', id: panel.id });
    page.append(box);
    if (lost.length) {
      box.append(el('h2', {}, panel.title), el('p', { class: 'bad' }, `This result has no ${lost.join(', ')}, which this panel needs. It was made by a different version.`));
      continue;
    }
    if (!panel.bare) box.append(el('h2', {}, panel.title));
    if (panel.lead) box.append(el('p', { class: 'lead' }, panel.lead));
    const { default: fill } = await import(`./panels/${panel.id}.js`);
    await fill(box, result);
    $('jump').append(el('a', { href: `#${panel.id}` }, panel.title));
  }
  $('title').textContent = result.title;
  document.title = result.title;
  $('door').hidden = true;
  for (const id of ['page', 'top', 'jump', 'foot']) $(id).hidden = false;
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
