import { big, count, el, large, limits, list, many, money, percent, table } from '/viewer/kit.js';

const page = document.getElementById('page');
const bar = document.getElementById('bar');
let timer = null;
let drawn = 0; // a slow reply for an old page is dropped

async function ask(path, body, raw = false) {
  const reply = await fetch(`/api/${path}`, body === undefined ? {} : {
    method: 'POST', headers: { 'X-SCND': '1', 'Content-Type': raw ? 'application/octet-stream' : 'application/json' }, body: raw ? body : JSON.stringify(body),
  });
  const answer = await reply.json().catch(() => ({ error: 'The desk stopped answering. Check its terminal window.' }));
  if (reply.status === 401) { await start(); throw new Error('Sign in again.'); }
  if (!reply.ok) throw new Error(answer.error ?? 'Something broke.');
  return answer;
}

const wrong = () => el('p', { class: 'bad lines', role: 'alert' });

// A button that shows it is working, and puts any problem beside itself.
function action(words, work, { busy = 'Working', kind = '', disabled = false, where } = {}) {
  const note = where ?? wrong();
  const button = el('button', { type: 'button', class: kind, disabled }, words);
  button.addEventListener('click', async () => {
    button.disabled = true;
    button.textContent = busy;
    note.textContent = '';
    try {
      await work();
    } catch (error) {
      note.textContent = error.message;
    }
    button.disabled = disabled;
    button.textContent = words;
  });
  return where ? button : el('div', { class: 'stack' }, button, note);
}

// --- The door ----------------------------------------------------------------------------------------------------------

function door(first) {
  clearTimeout(timer);
  bar.hidden = true;
  const note = wrong();
  const one = el('input', { id: 'one', type: 'password', autocomplete: first ? 'new-password' : 'current-password', required: true });
  const two = el('input', { id: 'two', type: 'password', autocomplete: 'new-password', required: true });
  const go = el('button', {}, first ? 'Set the password' : 'Open the desk');
  const form = el('form', {},
    el('h1', {}, first ? 'Set one password' : 'Open the desk'),
    first ? el('p', { class: 'soft' }, 'It opens this desk and locks every result file. It is stored nowhere, so nobody can recover it. Keep it in your password manager.') : null,
    el('div', { class: 'stack' }, el('label', { for: 'one' }, 'Password'), one),
    first ? el('div', { class: 'stack' }, el('label', { for: 'two' }, 'The same password again'), two) : null, go, note);
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (first && one.value !== two.value) { note.textContent = 'The two passwords differ.'; return; }
    go.disabled = true;
    note.textContent = '';
    try {
      await ask(first ? 'password' : 'signin', { password: one.value });
      await route();
    } catch (error) {
      note.textContent = error.message;
      one.select();
    }
    go.disabled = false;
  });
  page.replaceChildren(el('div', { class: 'door' }, form));
  one.focus();
}

// --- Studies ------------------------------------------------------------------------------------------------------------

async function studies() {
  const now = drawn += 1;
  const state = await ask('state');
  if (now !== drawn) return;
  const samples = state.samples.length ? action(state.cases.length ? 'Add the sample study' : 'Try the sample study', async () => { await ask('samples', {}); await route(); }, { kind: state.cases.length ? 'second' : '' }) : null;
  page.replaceChildren(
    el('div', { class: 'head' }, el('h1', {}, 'Studies'),
      el('p', { class: 'soft' }, 'Start a new one in Claude Code: type /scnd-brief and describe the client. It appears here once the brief is agreed.')),
    state.cases.length ? el('div', { class: 'studies' }, state.cases.map((c) => el('a', { href: `#/study/${c.id}` }, el('strong', {}, c.title), el('span', { class: 'soft' }, c.stage)))) : el('p', {}, 'No studies yet.'),
    el('div', { style: { marginTop: '28px' } }, samples ?? ''),
    el('p', { class: 'small soft', style: { marginTop: '48px' } }, `${count(state.functions)} functions in the library: ${list(state.libraries)}.`));
}

// --- One study ------------------------------------------------------------------------------------------------------------

const step = (title, open, ...parts) => el('section', { class: `step${open ? '' : ' later'}` }, el('h2', {}, title), el('div', { class: 'stack' }, parts));

function brief(c) {
  const asks = [`Goal: ${c.goal}.`];
  if (c.promise) asks.push(`${percent(c.promise.share)} of orders inside ${c.promise.hours} hours.`);
  if (c.budget) asks.push(`Budget ${money(c.budget)} a year.`);
  if (c.must_keep.length) asks.push(`${many(c.must_keep.length, 'existing site')} must stay.`);
  c.rules.forEach((r) => asks.push(`${r.name}.`));
  return el('div', { class: 'head' }, el('h1', {}, c.title), el('p', { class: 'soft' }, asks.join(' ')),
    el('p', { class: 'soft' }, `${many(c.customers, 'customer')}, ${many(c.sources, 'source')}, ${many(c.hubs, 'possible hub')}, ${c.counts.min ?? 1} to ${c.counts.max} warehouses.`));
}

const minutes = (s) => (s < 90 ? `${Math.max(1, Math.round(s))} seconds` : s < 5400 ? `${Math.round(s / 60)} minutes` : `${(s / 3600).toFixed(1)} hours`);

function working(task, words) {
  const left = task.seconds_left == null ? '' : `, about ${minutes(task.seconds_left)} left`;
  return el('div', { class: 'stack' }, el('p', {}, words, task.total ? ` ${count(task.done)} of ${count(task.total)}${left}` : ''),
    el('progress', { max: task.total || 1, value: task.total ? task.done : null, 'aria-label': words }));
}

function engines(c, refresh) {
  const { task } = c;
  if (task?.running && task.kind === 'engines') return step('1. Engines', true, working(task, 'Building and trying each engine on this study.'));
  const build = (words, kind) => action(words, async () => { await ask(`case/${c.id}/engines`, {}); await refresh(); }, { kind, disabled: c.busy });
  const failed = task?.kind === 'engines' && task.error ? el('p', { class: 'bad lines' }, task.error) : null;
  if (!c.engines) {
    return step('1. Engines', true, el('p', {}, 'Build 20 different engines from the function library. Each one is tried on this study at its expected numbers, which takes a minute or less.'), failed, build('Build 20 engines'));
  }
  const { engines: rows, possible, names, decisions } = c.engines;
  const fell = decisions.filter((d) => d.note);
  const differs = Object.keys(rows[0].choices).filter((job) => new Set(rows.map((r) => r.choices[job])).size > 1);
  const say = (r) => differs.map((job) => (r.choices[job] === 'leave out' ? `Without: ${names[job] ?? job}` : names[r.choices[job]] ?? r.choices[job])).join('. ');
  const note = wrong();
  const full = table([
    ['', (r) => (r.id === c.picked ? el('strong', {}, 'Picked') : action('Pick', async () => { await ask(`case/${c.id}/pick`, { engine: r.id }); await refresh(); }, { kind: 'second', where: note, busy: 'Picking', disabled: c.busy }))],
    ['Engine', (r) => el('div', {}, el('strong', {}, r.id), el('div', { class: 'soft small' }, say(r) || 'The only fit'))],
    ['Price a year', (r) => (r.problem ? '' : money(r.price)), true],
    ['Orders on time', (r) => (r.coverage == null ? '' : percent(r.coverage)), true],
    ['Space', (r) => (r.space ? `${count(r.space)} m²` : ''), true],
    ['Limits', (r) => (r.problem ? el('span', { class: 'bad' }, r.problem) : limits(r.meets_limits))],
    ['Warehouses', (r) => (r.problem ? '' : r.answer.names.join('; '))],
  ], rows);
  full.classList.add('engines');
  full.querySelectorAll('tbody tr').forEach((tr, k) => tr.classList.toggle('picked', rows[k].id === c.picked));
  const lead = el('p', {}, `${rows.length} engines out of ${count(possible)} that fit this brief, best fit first. All ran on the same expected numbers, so a price gap here comes from how each engine reasons.`);
  const by = el('p', { class: 'soft small' }, fell.length ? `The rules on each card scored them. The decision model gave no answer: ${fell[0].note}.` : `Scored by ${decisions.length && decisions[0].by !== 'rules' ? 'the decision model' : 'the rules on each card'}.`);
  const again = build('Build them again', 'plain');
  if (!c.picked) {
    const wide = step('1. Engines', true, lead, failed, full, note, by);
    wide.classList.add('wide');
    return wide;
  }
  const mine = rows.find((r) => r.id === c.picked);
  return step('1. Engines', true, el('p', {}, el('strong', {}, c.picked), mine ? `. ${say(mine)}.` : ', picked from an earlier build.'), failed,
    el('details', {}, el('summary', {}, `Compare all ${rows.length} and change the pick`), el('div', { class: 'stack' }, lead, full, note, by, again)));
}

function sheetStep(c, refresh) {
  if (!c.picked) return step('2. Numbers', false, el('p', {}, 'Pick an engine first. Its sheet then lists every number it needs.'));
  const note = wrong();
  const input = el('input', { type: 'file', accept: '.xlsx' });
  const label = el('label', { class: `button drop${c.checked ? ' second' : ''}` }, c.checked ? 'Upload another sheet' : 'Upload the checked sheet', input);
  input.addEventListener('change', async () => {
    note.textContent = '';
    label.firstChild.textContent = 'Reading';
    try {
      await ask(`case/${c.id}/sheet`, await input.files[0].arrayBuffer(), true);
      await refresh();
    } catch (error) {
      note.textContent = error.message;
      label.firstChild.textContent = 'Upload the checked sheet';
      input.value = '';
    }
  });
  const get = el('a', { class: `button${c.checked ? ' second' : ' second'}`, href: `/api/case/${c.id}/sheet`, download: '' }, 'Download the sheet');
  if (!c.checked) {
    return step('2. Numbers', true, el('p', {}, 'Every number this engine needs, with an estimate and its source. Type real figures over the estimates, ignore rows, choose hubs and trucks, then upload it.'),
      el('p', { class: 'soft' }, 'To have Claude Code research the weak estimates first, type /scnd-research there.'), el('div', { class: 'row' }, get, label), note);
  }
  const { summary: s, notes, learned } = c.checked;
  return step('2. Numbers', true,
    el('p', {}, `${many(s.numbers, 'number')}: ${count(s.yours)} yours, ${count(s.ignored)} ignored, the rest estimates. ${many(s.hubs, 'hub')} and ${many(s.trucks, 'truck')} in play.`, learned ? ` ${many(learned, 'figure')} of yours joined the World Model for later studies.` : ''),
    notes.length ? el('details', { open: true }, el('summary', {}, `${notes.length} worth a second look`), el('div', { class: 'stack' }, notes.map((n) => el('p', { class: 'small' }, n)))) : null,
    el('div', { class: 'row' }, get, label), note);
}

const figure = (value, words) => el('div', {}, el('strong', {}, value), el('span', { class: 'soft' }, words));

function runStep(c, refresh) {
  if (!c.checked) return step('3. Run', false, el('p', {}, 'Upload the checked sheet first. The exact number of scenarios and the time show here before anything runs.'));
  const { task, plan } = c;
  if (task?.running && (task.kind === 'run' || task.kind === 'pack')) {
    return step('3. Run', true, working(task, task.kind === 'pack' ? 'Locking the result file.' : 'Running on this machine.'),
      task.kind === 'run' ? action('Stop', async () => { await ask(`case/${c.id}/stop`, {}); }, { kind: 'second', busy: 'Stopping after this block' }) : null);
  }
  const time = el('input', { id: 'minutes', class: 'minutes', type: 'number', min: '1', max: '1440', value: String(plan?.minutes ?? 50) });
  const tally = action(plan ? 'Count again' : 'Count the scenarios', async () => { await ask(`case/${c.id}/plan`, { minutes: Number(time.value) }); await refresh(); }, { kind: plan ? 'second' : '', busy: 'Measuring this machine', disabled: c.busy });
  const ask4 = el('div', { class: 'row' }, el('label', { for: 'minutes' }, 'Longest run, in minutes'), time);
  const failed = task?.error && task.kind !== 'engines' ? el('p', { class: 'bad lines' }, task.error) : null;
  if (!plan) return step('3. Run', true, el('p', {}, 'The desk times this machine, then plans the largest honest run that fits.'), ask4, tally);
  const sentence = plan.mode === 'every'
    ? `Every combination of ${plan.tested.length} numbers at low, expected and high, with every tested disruption level.`
    : `An even spread across ${plan.tested.length} numbers and every disruption. Running every combination would take ${big(plan.everything.scenarios)} scenarios.`;
  return step('3. Run', true,
    el('div', { class: 'figures' }, figure(count(plan.scenarios), 'scenarios'), figure(count(plan.networks.tested), 'networks'), figure(large(plan.calculations), 'function results'), figure(minutes(plan.seconds), `on ${plan.workers} ${plan.workers === 1 ? 'core' : 'cores'}`)),
    el('p', {}, sentence),
    plan.held.length ? el('details', {}, el('summary', {}, `${plan.held.length} numbers stay at their expected value`), el('p', {}, `They barely move the answer: ${plan.held.join(', ')}.`)) : null,
    failed, action('Start the run', async () => { await ask(`case/${c.id}/start`, {}); await refresh(); }, { busy: 'Starting', disabled: c.busy, kind: c.runs.length ? 'second' : '' }),
    el('details', {}, el('summary', {}, 'Change the time'), el('div', { class: 'stack' }, ask4, tally)));
}

function results(c, refresh) {
  if (!c.runs.length) return step('4. Results', false, el('p', {}, 'Each finished run leaves one locked file here.'));
  const note = wrong();
  const size = (b) => (b > 1e6 ? `${(b / 1e6).toFixed(1)} MB` : `${Math.ceil(b / 1e3)} KB`);
  const rows = table([
    ['Run', (r) => el('div', {}, r.when, el('div', { class: 'soft small' }, r.engine))],
    ['Scenarios', (r) => (r.done < r.scenarios ? `${count(r.done)} of ${count(r.scenarios)}` : count(r.scenarios)), true],
    ['', (r) => {
      if (r.ready) {
        const at = `/api/case/${c.id}/result/${r.id}`;
        return el('div', { class: 'row' }, el('a', { class: 'button', href: `/viewer/?open=${encodeURIComponent(at)}`, target: '_blank', rel: 'noopener' }, 'Open the answer'), el('a', { href: at, download: '' }, `Download the locked file, ${size(r.bytes)}`));
      }
      if (c.task?.running && c.task.run === r.id) return el('span', { class: 'soft' }, 'Running');
      return action(r.done < r.scenarios ? 'Continue' : 'Finish', async () => { await ask(`case/${c.id}/continue`, { run: r.id }); await refresh(); }, { kind: 'second', where: note, busy: 'Starting', disabled: c.busy });
    }],
  ], c.runs);
  return step('4. Results', true, rows, note);
}

async function study(id) {
  const now = drawn += 1;
  const c = await ask(`case/${id}`);
  if (now !== drawn) return;
  clearTimeout(timer);
  const refresh = () => study(id);
  const held = page.querySelectorAll('details');
  const open = page.dataset.study === id ? [...held].filter((d) => d.open).map((d) => d.querySelector('summary').textContent) : [];
  page.replaceChildren(brief(c), engines(c, refresh), sheetStep(c, refresh), runStep(c, refresh), results(c, refresh));
  page.dataset.study = id;
  page.querySelectorAll('details').forEach((d) => { if (open.includes(d.querySelector('summary').textContent)) d.open = true; });
  if (c.busy) timer = setTimeout(() => { if (location.hash === `#/study/${id}`) refresh().catch(() => {}); }, 1000);
}

// --- The World Model ---------------------------------------------------------------------------------------------------------

async function world() {
  const now = drawn += 1;
  const w = await ask('world');
  if (now !== drawn) return;
  const note = wrong();
  const EFFECT = { detour: 'road distance', delay_days: 'days of delay', freight: 'truck rates', wage: 'wages', rent: 'rent', speed: 'truck speed', demand: 'demand' };
  const effect = ([name, v]) => (name === 'delay_days' ? `${v.join(', ')} ${EFFECT[name]}` : `${EFFECT[name]} × ${v.join(', ')}`);
  page.replaceChildren(
    el('div', { class: 'head' }, el('h1', {}, 'World Model'),
      el('p', { class: 'soft' }, `${many(w.size.facts, 'fact')}, ${count(w.size.human)} corrected by a person, and ${many(w.size.events, 'disruption')}. Client names never enter it.`)),
    el('div', { class: 'stack' },
      action('Read recent port disruptions', async () => {
        const r = await ask('world/portwatch', {});
        await world();
        page.querySelector('.told').textContent = `${r.read} events read, ${r.new} new. New ones start as ignored until you switch them on.`;
      }, { kind: 'second', busy: 'Asking PortWatch' }),
      el('p', { class: 'told soft', role: 'status' }), el('p', { class: 'small soft' }, w.credit), note),
    el('div', { style: { marginTop: '28px' } }, table([
      ['Disruption', (e) => el('div', {}, el('strong', {}, e.name), el('div', { class: 'soft' }, e.story))],
      ['Good, mid, worst', (e) => Object.entries(e.effects).map(effect).join('; ')],
      ['Chance of each', (e) => ['good', 'mid', 'worst'].map((k) => percent(e.likelihood[k])).join(', ')],
      ['Source', (e) => el('div', { class: 'small' }, e.source, el('div', { class: 'soft' }, `Grade ${e.grade}`))],
      ['Use in new studies', (e) => el('input', { type: 'checkbox', checked: e.use === 'Use', 'aria-label': `Use ${e.name} in new studies`,
        onchange: (event) => ask('world/use', { id: e.id, use: event.target.checked ? 'Use' : 'Ignore' }).catch((error) => { note.textContent = error.message; event.target.checked = !event.target.checked; }) })],
    ], w.events)));
}

async function route() {
  clearTimeout(timer);
  bar.hidden = false;
  const [, area, id] = location.hash.split('/');
  bar.querySelectorAll('a').forEach((a, k) => (k === 1) === (area === 'world') ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current'));
  try {
    if (area === 'study' && id) await study(id);
    else if (area === 'world') await world();
    else await studies();
  } catch (error) {
    if (!bar.hidden) page.replaceChildren(el('p', { class: 'bad lines' }, error.message), el('p', {}, el('a', { href: '#/' }, 'Back to the studies')));
  }
}

async function start() {
  const state = await (await fetch('/api/door')).json();
  if (state.open) await route();
  else door(!state.set);
}

document.getElementById('out').addEventListener('click', async () => { await ask('signout', {}); await start(); });
addEventListener('hashchange', () => { if (!bar.hidden) route(); });
await start();
