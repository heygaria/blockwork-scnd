"""The function library: thousands of cards read once, their code loaded only when an engine uses it."""

import hashlib
import importlib.util
import inspect
import json
import re
import sys
from pathlib import Path

from blockwork_scnd.contract import Card, ContractError, read_card

LOOK = ("name", "logo", "area", "accent", "on_accent", "new", "mark", "ink", "two", "three")  # two and three are the second and third chart colours
COLOUR = re.compile(r"^#[0-9a-fA-F]{6}$")
SCOPES = ("one", "category", "hub", "truck", "node")
_loaded: dict = {}


def fingerprint(folder: Path) -> str:
    """One hash over the files that decide a function's answer."""
    digest = hashlib.sha256()
    for name in ("card.json", "python.py"):
        path = folder / name
        if path.exists():
            digest.update(name.encode() + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


def load_code(folder: Path):
    """The function's run(), loaded from its own python.py."""
    path = folder / "python.py"
    key = (str(path.resolve()), path.stat().st_mtime_ns if path.exists() else 0)
    if key not in _loaded:
        if not path.exists():
            raise ContractError(f"{folder.name}: python.py is missing")
        name = "scnd_block_" + hashlib.sha256(key[0].encode()).hexdigest()[:16]
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
        if not callable(getattr(module, "run", None)):
            raise ContractError(f"{folder.name}: python.py must define run()")
        _loaded[key] = module.run
    return _loaded[key]


def check_code(card: Card) -> list[str]:
    """Does run() take exactly what the card says it needs?"""
    run = load_code(card.folder)
    want = {p.name for p in card.needs} | ({"use"} if card.uses else set())
    have = [p.name for p in inspect.signature(run).parameters.values()]
    problems = []
    if not have or have[0] != "xp":
        problems.append(f"{card.id}: run() takes xp first (the array toolkit), then its needs by name")
    missing, extra = want - set(have[1:]), set(have[1:]) - want
    if missing:
        problems.append(f"{card.id}: the card needs {', '.join(sorted(missing))}, which run() does not take")
    if extra:
        problems.append(f"{card.id}: run() takes {', '.join(sorted(extra))}, which the card does not list")
    return problems


class Library:
    """Cards and variables from one or more library folders."""

    def __init__(self, folders):
        self.folders = [Path(f).resolve() for f in folders]
        self.cards: dict[str, Card] = {}
        self.variables: dict[str, dict] = {}
        self.names: list[str] = []
        self.private = False
        self.facts: dict = {}  # what a brief is taken to say when it is silent, for facts only this library's rules read
        self.look: dict = {}  # a name, colours and a logo for the result page, when a library brings its own
        self.words: dict[str, str] = {}  # plain words for the figures that pass between functions
        for folder in self.folders:
            about = folder / "library.json"
            if not about.exists():
                raise ContractError(f"{folder} is not a library: library.json is missing")
            info = json.loads(about.read_text(encoding="utf-8"))
            self.names.append(info["name"])
            self.private |= bool(info.get("private"))
            self.facts = info.get("facts", {}) | self.facts
            if not self.look and (folder / "look.json").exists():
                self.look = check_look(json.loads((folder / "look.json").read_text(encoding="utf-8")), folder)
            if (folder / "words.json").exists():
                self.words = check_words(json.loads((folder / "words.json").read_text(encoding="utf-8")), folder) | self.words
            for path in sorted((folder / "functions").glob("*/card.json")):
                card = read_card(path.parent)
                if card.id in self.cards:
                    raise ContractError(f"{card.id} is in two libraries: {self.cards[card.id].folder} and {card.folder}")
                self.cards[card.id] = card
            variables = folder / "variables.json"
            if variables.exists():
                for name, row in json.loads(variables.read_text(encoding="utf-8")).items():
                    self.variables[name] = check_variable(name, row)
        for card in self.cards.values():
            if card.core and card.core not in self.cards:
                raise ContractError(f"{card.id}: its core function {card.core} is in no library")
            if card.core:
                core = self.cards[card.core]
                if {p.name for p in core.gives} != {p.name for p in card.gives}:
                    raise ContractError(f"{card.id}: a variant gives exactly what {card.core} gives")
                if card.stage != core.stage:
                    raise ContractError(f"{card.id}: a variant runs at the same stage as {card.core}")
            for used in card.uses:
                if used not in self.cards:
                    raise ContractError(f"{card.id}: it uses {used}, which is in no library")

    def job(self, card: Card) -> str:
        return self.cards[card.core].job if card.core else card.job

    def always(self, card: Card) -> bool:
        return self.cards[card.core].always if card.core else card.always


def check_look(look: dict, folder: Path) -> dict:
    """Colours are plain hex and a logo is an image inside the file, so a look can never carry code or reach outside."""
    for name, value in look.items():
        fine = isinstance(value, str) and (name == "name" or (name == "area" and value in ("m2", "sqft")) or (name == "logo" and value.startswith("data:image/")) or COLOUR.match(value))
        if name not in LOOK or not fine:
            raise ContractError(f"{folder.name}/look.json: {name} is not understood. It may hold {', '.join(LOOK)}; colours look like #1d5f8a, and area is m2 or sqft")
    return look


def check_words(words: dict, folder: Path) -> dict:
    for name, said in words.items():
        if not isinstance(said, str) or not 0 < len(said) <= 80:
            raise ContractError(f"{folder.name}/words.json: {name} needs a few plain words, 80 letters at most")
    return words


def check_variable(name: str, row: dict) -> dict:
    """Every number an engine asks for says its unit, its range and what 'ignore' turns it into."""
    for key in ("label", "unit", "scope", "low", "expected", "high", "ignore", "ignore_means", "source", "grade"):
        if key not in row:
            raise ContractError(f"variable {name}: {key!r} is missing")
    if row.get("every_size") and row["scope"] != "truck":
        raise ContractError(f"variable {name}: every_size is for truck numbers only")
    if row["scope"] not in SCOPES:
        raise ContractError(f"variable {name}: scope must be one of {', '.join(SCOPES)}")
    if not row["low"] <= row["expected"] <= row["high"]:
        raise ContractError(f"variable {name}: low, expected and high must rise in that order")
    if row["grade"] not in "ABCD":
        raise ContractError(f"variable {name}: grade must be A, B, C or D")
    return row
