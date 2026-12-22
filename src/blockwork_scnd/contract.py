"""The rules a function must follow to join the library: its card, its shape and its names.

A function is one folder: card.json (the contract), python.py (the code), and a twin in C or JS.
The frame joins functions by name: a function that needs `cost_rent` is fed by whichever function gives it.
"""

import ast
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

# Every value is an array with these axes, always in this order. A value that does not change along an axis
# has size 1 there, so any two values can be multiplied or added without reshaping.
AXES = {
    "s": "scenario",
    "o": "network under test (a set of hubs and trucks)",
    "j": "warehouse slot inside a network",
    "i": "customer or source",
    "m": "goods category",
}
ORDER = "sojim"
SIZE = "v"  # truck size: a sixth axis, held only by numbers that list a whole fleet
BESIDE = ("asis_", "lowest_")  # a value of today's network, or of the cheapest network that qualifies

STAGES = {
    "tool": "never run on its own; other functions call it",
    "place": "once per case, before hubs are chosen; arrays hold only the axes the card names",
    "refine": "once per case, after a first pass; arrays hold only the axes the card names",
    "network": "for every scenario and network; arrays hold all five axes",
    "answer": "for every scenario, across warehouse counts; arrays are scenario by count",
    "report": "for the named endings only; arrays hold only the axes the card names",
}
FREE_AXES = {"v": "truck size", "n": "warehouse count", "z": "belt in the catalogue", "r": "restart", "a": "any list"}
ID = re.compile(r"^[A-Z][A-Z0-9]*(-[A-Z0-9]+)*-\d{2}[a-z]?(@[a-z0-9-]+)?$")
NAME = re.compile(r"^[a-z][a-z0-9_]*$")
TWINS = ("c", "js")
SPOT = re.compile(r"\{([a-z][a-z0-9_]*)(?::(money|percent|whole))?\}")  # a value inside a sentence, such as {change:money}


class ContractError(ValueError):
    """A block breaks the frame's rules. The message says which block and what to change."""


@dataclass(frozen=True)
class Port:
    name: str
    axes: str = ""
    unit: str = ""
    optional: bool = False
    label: str = ""  # plain words for the result page


def base_name(name: str) -> str:
    """The value a name refers to, without the prefix that says whose it is."""
    return next((name.removeprefix(p) for p in ("by_count_", *BESIDE) if name.startswith(p)), name)


@dataclass(frozen=True)
class Card:
    id: str
    name: str
    does: str
    family: str
    group: str
    stage: str
    version: str
    needs: tuple
    gives: tuple
    folder: Path = field(compare=False)
    core: str | None = None
    tags: dict = field(default_factory=dict, compare=False)
    slot: str | None = None
    always: bool = True
    when: str | None = None
    if_left_out: str = ""
    points: tuple = field(default=(), compare=False)
    when_off: dict = field(default_factory=dict, compare=False)
    uses: tuple = ()
    helper: bool = False
    twin: str | None = None
    no_twin_because: str = ""
    dims: dict = field(default_factory=dict, compare=False)
    draw: dict = field(default_factory=dict, compare=False)
    example: dict = field(default_factory=dict, compare=False)
    example_source: str = ""
    says: tuple = field(default=(), compare=False)

    @property
    def is_switch(self) -> bool:
        return not self.always and self.slot is None

    @property
    def job(self) -> str:
        """The place this function fills: its slot, or its own ID. A variant fills its core function's place."""
        return self.slot or (self.core or self.id)


def _ports(where: str, rows, kind: str) -> tuple:
    out, seen = [], set()
    for row in rows:
        port = Port(row["name"], row.get("axes", ""), row.get("unit", ""), bool(row.get("optional", False)), row.get("label", ""))
        if not NAME.match(port.name):
            raise ContractError(f"{where}: {kind} name {port.name!r} must be small letters, digits and underscores")
        if port.name in seen:
            raise ContractError(f"{where}: {kind} lists {port.name} twice")
        for axis in port.axes:
            if axis not in AXES and axis not in FREE_AXES:
                raise ContractError(f"{where}: {port.name} has an unknown axis {axis!r}")
        seen.add(port.name)
        out.append(port)
    return tuple(out)


def read_card(folder: Path) -> Card:
    """Read and check one function's card."""
    path = folder / "card.json"
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ContractError(f"{folder.name}: card.json is missing") from None
    except json.JSONDecodeError as error:
        raise ContractError(f"{folder.name}: card.json is not readable ({error})") from None
    where = raw.get("id", folder.name)
    for key in ("id", "name", "does", "family", "group", "stage", "version", "needs", "gives"):
        if key not in raw:
            raise ContractError(f"{where}: the card has no {key!r}")
    if not ID.match(raw["id"]):
        raise ContractError(f"{where}: an ID looks like DEMO-04, DEMO-04a or DEMO-04@cold-chain")
    if raw["stage"] not in STAGES:
        raise ContractError(f"{where}: stage must be one of {', '.join(STAGES)}")
    core = raw.get("core")
    if ("@" in raw["id"]) != bool(core):
        raise ContractError(f"{where}: a variant has an @ in its ID and names its core function; a core function has neither")
    if core and raw["id"].split("@")[0] != core:
        raise ContractError(f"{where}: a variant's ID starts with its core function's ID, {core}@…")
    twin = raw.get("twin")
    if twin not in (*TWINS, None):
        raise ContractError(f"{where}: twin must be c, js or null")
    if twin is None and not core and not raw.get("no_twin_because"):
        raise ContractError(f"{where}: name a twin (c or js), or say why it has none in no_twin_because")
    gives = _ports(where, raw["gives"], "gives")
    needs = _ports(where, raw["needs"], "needs")
    if not gives:
        raise ContractError(f"{where}: a function must give something")
    when_off = raw.get("when_off", {})
    names = {p.name for p in needs}
    for given, stand_in in when_off.items():
        if given not in {p.name for p in gives}:
            raise ContractError(f"{where}: when_off names {given}, which it does not give")
        if stand_in is not None and stand_in not in names:
            raise ContractError(f"{where}: when_off uses {stand_in}, which it does not need")
    always = bool(raw.get("always", True))
    if not always and raw.get("slot") is None and not core and set(when_off) != {p.name for p in gives if p.name in when_off}:
        raise ContractError(f"{where}: a switchable function says what stands in for each output in when_off")
    for text in (raw.get("when"), *(p[0] for p in raw.get("points", [])), *(p[0] for p in raw.get("says", []))):
        if text:
            check_rule(where, text)
    for rule, sentence in raw.get("says", []):
        words = {n.id for n in ast.walk(ast.parse(rule, mode="eval")) if isinstance(n, ast.Name)} | {m[1] for m in SPOT.finditer(sentence)}
        lost = words - names - {p.name for p in gives}
        if lost:
            raise ContractError(f"{where}: a sentence in says reads {', '.join(sorted(lost))}, which the function neither needs nor gives")
    return Card(
        id=raw["id"], name=raw["name"], does=raw["does"], family=raw["family"], group=raw["group"], stage=raw["stage"],
        version=raw["version"], needs=needs, gives=gives, folder=folder, core=core, tags=raw.get("tags", {}),
        slot=raw.get("slot"), always=always, when=raw.get("when"), if_left_out=raw.get("if_left_out", ""),
        points=tuple(tuple(p) for p in raw.get("points", [])), when_off=when_off, uses=tuple(raw.get("uses", [])),
        helper=bool(raw.get("helper", False)),
        twin=twin, no_twin_because=raw.get("no_twin_because", ""), dims=raw.get("dims", {}), draw=raw.get("draw", {}),
        example=raw.get("example", {}), example_source=raw.get("example_source", ""),
        says=tuple(tuple(p) for p in raw.get("says", [])),
    )


# --- Rules in cards: a tiny language over the facts of a case ------------------------------------------------

_ALLOWED = (ast.Expression, ast.BoolOp, ast.And, ast.Or, ast.UnaryOp, ast.Not, ast.Compare, ast.Name, ast.Load, ast.Constant,
            ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.In, ast.NotIn, ast.Tuple, ast.List)


def check_rule(where: str, text: str) -> None:
    try:
        tree = ast.parse(text, mode="eval")
    except SyntaxError:
        raise ContractError(f"{where}: the rule {text!r} is not readable") from None
    for node in ast.walk(tree):
        if not isinstance(node, _ALLOWED):
            raise ContractError(f"{where}: the rule {text!r} may only compare facts, with and, or, not")


def rule_holds(text: str | None, facts: dict, where: str = "a rule") -> bool:
    """True when the rule holds for this case. Only comparisons of named facts can run."""
    if not text:
        return True
    check_rule(where, text)

    def value(node):
        if isinstance(node, ast.Expression):
            return value(node.body)
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, (ast.Tuple, ast.List)):
            return [value(x) for x in node.elts]
        if isinstance(node, ast.Name):
            if node.id not in facts:
                raise ContractError(f"{where}: the rule {text!r} asks for {node.id!r}, a fact no brief supplies")
            return facts[node.id]
        if isinstance(node, ast.UnaryOp):
            return not value(node.operand)
        if isinstance(node, ast.BoolOp):
            parts = (value(x) for x in node.values)
            return all(parts) if isinstance(node.op, ast.And) else any(parts)
        left = value(node.left)
        for op, right_node in zip(node.ops, node.comparators, strict=True):
            right = value(right_node)
            ok = {
                ast.Eq: lambda a, b: a == b, ast.NotEq: lambda a, b: a != b,
                ast.Lt: lambda a, b: a is not None and b is not None and a < b,
                ast.LtE: lambda a, b: a is not None and b is not None and a <= b,
                ast.Gt: lambda a, b: a is not None and b is not None and a > b,
                ast.GtE: lambda a, b: a is not None and b is not None and a >= b,
                ast.In: lambda a, b: a in b, ast.NotIn: lambda a, b: a not in b,
            }[type(op)](left, right)
            if not ok:
                return False
            left = right
        return True

    return bool(value(ast.parse(text, mode="eval")))
