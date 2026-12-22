import { segments } from '../kit.js';

// For sharing a screen. The file still holds everything, so it goes to nobody outside.
export default function fill(box, result, view) {
  const names = [`${result.look?.name ?? 'Full'} view`, 'Client view'];
  view.watch(() => box.replaceChildren(segments(names, Number(view.client), (k) => { if (view.client !== Boolean(k)) view.look(Boolean(k)); }, 'Who is looking')));
}
