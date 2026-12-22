"""One shared test file for every language: the worked example and random draws go to Python and to the twin alike.

A twin is a second version of a core function in C or JavaScript, written from the spec and never from the Python.
It catches slips in the code. A wrong formula in the spec passes here, which is why a known case is tested as well.
"""

import ctypes
import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from blockwork_scnd.contract import ORDER, SIZE, Card, ContractError
from blockwork_scnd.library import load_code

DIM_NAMES = "jimnzarv"  # a C twin reads its sizes in this order, so a new axis goes at the end
DEFAULT_DIMS = {"j": 1, "i": 1, "m": 1, "n": 3, "z": 4, "a": 3, "r": 2, "v": 3}
TOLERANCE = 1e-9
JS_RUNNER = """
import { readFileSync } from 'node:fs';
const job = JSON.parse(readFileSync(0, 'utf8'));
const out = {};
for (const [id, one] of Object.entries(job)) {
  const twin = await import(one.path);
  out[id] = one.trials.map((values) => twin.run(values, one.dims));
}
process.stdout.write(JSON.stringify(out, (k, v) => (typeof v === 'number' && !Number.isFinite(v) ? String(v) : v)));
"""


def axes_of(card: Card, axes: str) -> str:
    """The axes one trial holds: scenario and network fall away, since a trial is one of each."""
    return "".join(a for a in axes if a not in {"network": "so", "answer": "s"}.get(card.stage, ""))


def dims_of(card: Card) -> dict:
    return {**DEFAULT_DIMS, **card.dims}


def trials(card: Card, count: int, seed: int) -> list[dict]:
    """The worked example, then random inputs from the ranges on the card."""
    rng, dims, out = np.random.default_rng([seed, *card.id.encode()]), dims_of(card), []
    for _ in range(count):
        one = {}
        for port in card.needs:
            shape = tuple(dims[a] for a in axes_of(card, port.axes))
            how = card.draw.get(port.name)
            if how is None:
                if port.optional:
                    one[port.name] = None
                    continue
                raise ContractError(f"{card.id}: the card's draw has no range for {port.name}")
            if "maybe" in how and rng.random() > how["maybe"]:
                one[port.name] = None
                continue
            if "range" in how:
                low, high = how["range"]
                value = rng.uniform(low, high, shape)
            elif "whole" in how:
                low, high = how["whole"]
                value = rng.integers(low, high + 1, shape).astype(float)
            elif "pick" in how:
                value = rng.choice(np.array(how["pick"], float), shape)
            elif "one_of" in how:  # exactly one 1 along the first axis
                value = np.zeros(shape)
                hit = rng.integers(0, shape[0], shape[1:])
                np.put_along_axis(value, hit[None], 1.0, 0)
            elif "shares" in how:  # positive shares that add to 1 along the first axis
                value = rng.uniform(0.05, 1.0, shape)
                value = value / value.sum(0, keepdims=True)
            elif "counting" in how:
                value = np.arange(how["counting"], how["counting"] + shape[0], dtype=float)
            elif "falling" in how:
                low, high = how["falling"]
                value = -np.sort(-rng.uniform(low, high, shape), axis=-1)
            elif "rising" in how:
                low, high = how["rising"]
                value = np.sort(rng.uniform(low, high, shape), axis=-1)
            elif "open" in how:  # slots fill from the front, as the frame packs them
                value = (np.arange(shape[0]) < rng.integers(1, shape[0] + 1)).astype(float)
            else:
                raise ContractError(f"{card.id}: the draw for {port.name} is not understood")
            one[port.name] = np.asarray(value).tolist()
        out.append(one)
    return out


def python_answers(card: Card, inputs: list[dict], uses: dict | None = None) -> list[dict]:
    """Run the Python block on many trials at once, the way the engine calls it."""
    run, count = load_code(card.folder), len(inputs)
    extra = {"use": uses} if card.uses else {}
    if card.stage in ("network", "answer"):
        groups: dict = {}
        for k, one in enumerate(inputs):
            groups.setdefault(tuple(sorted(n for n, v in one.items() if v is None)), []).append(k)
        out = [None] * count
        for empty, places in groups.items():
            taken = {}
            for port in card.needs:
                if port.name in empty:
                    taken[port.name] = None
                    continue
                stack = np.array([inputs[k][port.name] for k in places], float)
                axes = axes_of(card, port.axes)
                if card.stage == "network":
                    sizes = dict(zip(axes, stack.shape[1:], strict=True))
                    taken[port.name] = stack.reshape(len(places), *[sizes.get(a, 1) for a in (ORDER + SIZE if SIZE in axes else ORDER)[1:]])
                else:
                    taken[port.name] = stack.reshape(len(places), -1)
            given = run(np, **taken, **extra)
            for spot, k in enumerate(places):
                out[k] = {}
                for port in card.gives:
                    array = np.asarray(given[port.name], float)
                    array = np.broadcast_to(array, (len(places), *array.shape[1:]))[spot]
                    sizes = [dims_of(card)[a] for a in axes_of(card, port.axes)]
                    if card.stage == "network":
                        want = tuple(dims_of(card)[a] if a in port.axes and a != "o" else 1 for a in ORDER[1:])
                        array = np.broadcast_to(array, want)
                    out[k][port.name] = array.reshape(sizes).tolist()
        return out
    out = []
    for one in inputs:
        given = run(np, **{n: (None if v is None else np.asarray(v, float)) for n, v in one.items()}, **extra)
        out.append({p.name: padded(card, p, np.asarray(given[p.name], float)).tolist() for p in card.gives})
    return out


def padded(card: Card, port, array: np.ndarray) -> np.ndarray:
    """A list that can come back short (axis a) is filled with zeros, as a twin's fixed-size output is."""
    if "a" not in port.axes:
        return array
    lack = [(0, max(0, dims_of(card)[a] - size) if a == "a" else 0) for a, size in zip(port.axes, array.shape, strict=True)]
    return np.pad(array, lack)


def compiler() -> str | None:
    return shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")


def c_answers(card: Card, inputs: list[dict]) -> list[dict]:
    source = card.folder / "twin.c"
    digest = hashlib.sha256(source.read_bytes()).hexdigest()[:20]
    built = Path(tempfile.gettempdir()) / "scnd-twins" / f"{digest}.so"
    if not built.exists():
        built.parent.mkdir(exist_ok=True)
        made = built.with_suffix(f".{np.random.randint(1 << 30)}.tmp")
        done = subprocess.run([compiler(), "-O2", "-std=c11", "-Wall", "-ffp-contract=off", "-shared", "-fPIC", str(source), "-o", str(made), "-lm"],
                              capture_output=True, text=True)
        if done.returncode:
            raise ContractError(f"{card.id}: the C twin does not build:\n{done.stderr[-1500:]}")
        made.replace(built)
    lib = ctypes.CDLL(str(built))
    pointer = ctypes.POINTER(ctypes.c_double)
    dims = dims_of(card)
    sizes = (ctypes.c_int * len(DIM_NAMES))(*[dims[a] for a in DIM_NAMES])
    out = []
    for one in inputs:
        arrays = [None if one[p.name] is None else np.ascontiguousarray(one[p.name], dtype=float).ravel() for p in card.needs]
        shapes = [tuple(dims[a] for a in axes_of(card, p.axes)) for p in card.gives]
        given = [np.zeros(int(np.prod(s)) or 1) for s in shapes]
        ins = (pointer * max(len(arrays), 1))(*[pointer() if a is None else a.ctypes.data_as(pointer) for a in arrays])
        outs = (pointer * len(given))(*[g.ctypes.data_as(pointer) for g in given])
        lib.run(ins, outs, sizes)
        out.append({p.name: g.reshape(s).tolist() for p, g, s in zip(card.gives, given, shapes, strict=True)})
    return out


def js_answers(cards: list, inputs: dict) -> dict:
    """All JS twins in one go, since starting Node once is quicker than once per function."""
    job = {c.id: {"path": (c.folder / "twin.js").resolve().as_uri(), "trials": inputs[c.id], "dims": dims_of(c)} for c in cards}
    done = subprocess.run([shutil.which("node"), "--input-type=module", "-e", JS_RUNNER], input=json.dumps(job), capture_output=True, text=True)
    if done.returncode:
        raise ContractError(f"a JS twin stopped:\n{done.stderr[-1500:]}")
    return json.loads(done.stdout)


def gap(a, b) -> float:
    """The largest difference between two answers, relative to their size."""
    a, b = np.asarray(a, float).ravel(), np.asarray(b, float).ravel()
    if a.shape != b.shape:
        return float("inf")
    if not a.size:
        return 0.0
    same = (a == b) | (np.isnan(a) & np.isnan(b))
    with np.errstate(invalid="ignore"):
        apart = np.abs(a - b) / np.maximum(1.0, np.maximum(np.abs(a), np.abs(b)))
    return float(np.max(np.where(same, 0.0, np.where(np.isfinite(apart), apart, np.inf))))


def tools_for(card: Card, cards: dict) -> dict:
    out = {}
    for used in card.uses:
        inner = cards[used]
        code, tools = load_code(inner.folder), tools_for(inner, cards) if inner.uses else None
        out[used] = lambda code=code, tools=tools, **v: code(np, **v, **({"use": tools} if tools else {}))
    return out


def check_example(card: Card, cards: dict) -> str | None:
    """Python must reproduce the worked example on the card."""
    if not card.example:
        return f"{card.id}: the card has no worked example"
    given = {p.name: card.example["in"].get(p.name) for p in card.needs}
    answer = python_answers(card, [given], tools_for(card, cards))[0]
    for name, value in card.example["out"].items():
        apart = gap(answer[name], value)
        if apart > float(card.example.get("tolerance", TOLERANCE)):
            return f"{card.id}: the worked example gives {name} = {answer[name]}, and the card says {value}"
    return None


def compare(cards: dict, count: int = 200, seed: int = 42, only=None) -> dict:
    """Every twin against its Python on the same inputs. Returns what agreed, what failed and what was skipped."""
    result = {"agreed": {}, "failed": {}, "skipped": {}, "trials": count}
    chosen = [c for c in cards.values() if c.twin and (only is None or c.id in only)]
    have = {"c": compiler() is not None, "js": shutil.which("node") is not None}
    inputs, answers = {}, {}
    for card in chosen:
        path = card.folder / f"twin.{card.twin}"
        if not path.exists():
            result["failed"][card.id] = f"the card names a {card.twin.upper()} twin, and {path.name} is missing"
        elif not have[card.twin]:
            result["skipped"][card.id] = "no C compiler on this machine" if card.twin == "c" else "Node is missing on this machine"
        else:
            example = [{p.name: card.example["in"].get(p.name) for p in card.needs}] if card.example else []
            same_size = all(np.shape(example[0][p.name]) == tuple(dims_of(card)[a] for a in axes_of(card, p.axes))
                            for p in card.needs if example and example[0][p.name] is not None) if example else False
            inputs[card.id] = (example if same_size else []) + trials(card, count, seed)
            answers[card.id] = python_answers(card, inputs[card.id], tools_for(card, cards))
    js = [c for c in chosen if c.id in inputs and c.twin == "js"]
    others = js_answers(js, inputs) if js else {}
    for card in chosen:
        if card.id not in inputs:
            continue
        theirs = others[card.id] if card.twin == "js" else c_answers(card, inputs[card.id])
        worst, where = 0.0, None
        for k, (mine, other) in enumerate(zip(answers[card.id], theirs, strict=True)):
            for port in card.gives:
                apart = gap(mine[port.name], other.get(port.name, float("nan")))
                if apart > worst:
                    worst, where = apart, (k, port.name)
        if worst > float(card.example.get("twin_tolerance", TOLERANCE)):
            k, name = where
            result["failed"][card.id] = (f"{name} differs by {worst:.2e} on trial {k}: Python {answers[card.id][k][name]}, "
                                         f"{card.twin.upper()} {theirs[k].get(name)}, inputs {json.dumps(inputs[card.id][k])[:900]}")
        else:
            result["agreed"][card.id] = worst
    return result
