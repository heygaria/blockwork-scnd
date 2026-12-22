// Opens a locked result on this page. The file and the password go nowhere.

const MAGIC = 'SCNDLOCK1\n';

export class CannotOpen extends Error {}

// The parts of a ZIP, read from its list at the end. Handles stored and deflated parts.
export async function zipParts(blob) {
  const tail = new DataView(await blob.slice(Math.max(0, blob.size - 66000)).arrayBuffer());
  let end = tail.byteLength - 22;
  while (end >= 0 && tail.getUint32(end, true) !== 0x06054b50) end -= 1;
  if (end < 0) throw new CannotOpen('This is no SCND result file.');
  const count = tail.getUint16(end + 10, true);
  const list = new DataView(await blob.slice(tail.getUint32(end + 16, true), tail.getUint32(end + 16, true) + tail.getUint32(end + 12, true)).arrayBuffer());
  const parts = new Map();
  for (let spot = 0, k = 0; k < count; k += 1) {
    if (list.getUint32(spot, true) !== 0x02014b50) throw new CannotOpen('This is no SCND result file.');
    const [names, extra, note] = [28, 30, 32].map((at) => list.getUint16(spot + at, true));
    const name = new TextDecoder().decode(new Uint8Array(list.buffer, spot + 46, names));
    parts.set(name, { method: list.getUint16(spot + 10, true), size: list.getUint32(spot + 20, true), at: list.getUint32(spot + 42, true) });
    spot += 46 + names + extra + note;
  }
  return parts;
}

export async function readPart(blob, part) {
  const head = new DataView(await blob.slice(part.at, part.at + 30).arrayBuffer());
  const start = part.at + 30 + head.getUint16(26, true) + head.getUint16(28, true);
  const body = blob.slice(start, start + part.size);
  if (part.method === 0) return body;
  if (part.method !== 8) throw new CannotOpen('This is no SCND result file.');
  return new Response(body.stream().pipeThrough(new DecompressionStream('deflate-raw'))).blob();
}

async function unlock(blob, password) {
  const header = new Uint8Array(await blob.slice(0, MAGIC.length + 20).arrayBuffer());
  if (new TextDecoder().decode(header.slice(0, MAGIC.length)) !== MAGIC) throw new CannotOpen('This is no SCND result file.');
  const salt = header.slice(MAGIC.length, MAGIC.length + 16);
  const rounds = new DataView(header.buffer).getUint32(MAGIC.length + 16);
  if (rounds < 100000 || rounds > 10000000) throw new CannotOpen('This is no SCND result file.');
  const typed = await crypto.subtle.importKey('raw', new TextEncoder().encode(password), 'PBKDF2', false, ['deriveKey']);
  const key = await crypto.subtle.deriveKey({ name: 'PBKDF2', hash: 'SHA-256', salt, iterations: rounds }, typed, { name: 'AES-GCM', length: 256 }, false, ['decrypt']);
  const pieces = [];
  let [at, number, last] = [header.length, 0, 0];
  while (!last) {
    const head = await blob.slice(at, at + 17).arrayBuffer();
    if (head.byteLength !== 17) throw new CannotOpen('This file is cut short. Download it again.');
    last = new DataView(head).getUint8(0);
    const size = new DataView(head).getUint32(1);
    const check = new Uint8Array(header.length + 5);
    check.set(header);
    new DataView(check.buffer).setUint32(header.length, number);
    check[header.length + 4] = last;
    try {
      pieces.push(await crypto.subtle.decrypt({ name: 'AES-GCM', iv: new Uint8Array(head, 5, 12), additionalData: check }, key, await blob.slice(at + 17, at + 17 + size).arrayBuffer()));
    } catch {
      throw new CannotOpen('Wrong password, or the file was changed.');
    }
    at += 17 + size;
    number += 1;
  }
  if (at !== blob.size) throw new CannotOpen('This file has extra data at its end, so it was changed.');
  return new Blob(pieces);
}

export async function openResult(file, password) {
  if (!globalThis.crypto?.subtle) throw new CannotOpen('This page cannot unlock files here. Open the viewer from the desk or from a secure address.');
  const outer = await zipParts(file);
  if (!outer.has('view.lock')) throw new CannotOpen('This is no SCND result file.');
  const inner = await unlock(await readPart(file, outer.get('view.lock')), password);
  const parts = await zipParts(inner);
  return JSON.parse(await (await readPart(inner, parts.get('result.json'))).text());
}
