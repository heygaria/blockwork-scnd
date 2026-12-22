"""Does every block keep its promises? One command checks a whole library before anything is released."""

import ast

from blockwork_scnd import twins
from blockwork_scnd.contract import BESIDE
from blockwork_scnd.library import Library, check_code
from blockwork_scnd.model import CURVES, SUPPLIED

MAY_IMPORT = {"math", "numpy"}
NEVER = {"open", "eval", "exec", "compile", "__import__", "input", "globals", "breakpoint"}
NO_FILES = {"load", "save", "savez", "savez_compressed", "loadtxt", "savetxt", "genfromtxt", "fromfile", "tofile", "memmap", "dump", "lib", "ctypeslib"}
FROM_FRAME = {"swap_freight", "swap_rent", "first_freight", "first_fixed", "best_serve_km", "by_count_objective", "by_count_hard_ok"}


def check_safe(card) -> list[str]:
    """A function computes and does nothing else: no files, no network, no imports beyond maths."""
    problems = []
    for node in ast.walk(ast.parse((card.folder / "python.py").read_text(encoding="utf-8"))):
        names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""] if isinstance(node, ast.ImportFrom) else []
        problems += [f"{card.id}: it imports {n}; a function may import only {', '.join(sorted(MAY_IMPORT))}" for n in names if n not in MAY_IMPORT]
        if isinstance(node, ast.Name) and node.id in NEVER:
            problems.append(f"{card.id}: it uses {node.id}, which a function never needs")
        if isinstance(node, ast.Attribute) and (node.attr.startswith("__") or node.attr in NO_FILES):
            problems.append(f"{card.id}: it reaches for {node.attr}, which a function never needs")
    return problems


def check_wiring(library: Library) -> list[str]:
    """Every input a card needs must come from the frame, a number on the sheet, or another function.

    Tools get their inputs from whoever calls them, and helpers join only an engine that already asks for them."""
    given = {p.name for c in library.cards.values() for p in c.gives}
    beside = {prefix + n for prefix in BESIDE for n in given | set(SUPPLIED)}
    known = beside | given | set(SUPPLIED) | set(CURVES) | set(library.variables) | FROM_FRAME | {f"by_count_{n}" for n in given | set(SUPPLIED)}
    return [f"{c.id}: nothing gives {p.name}" for c in library.cards.values() 
            for p in c.needs if c.stage != "tool" and not c.helper and not p.optional and p.name not in known]


def check_library(library: Library, count: int = 200) -> dict:
    """Shape, safety, wiring, worked examples and twins. `problems` is empty when the library may be released."""
    problems = check_wiring(library)
    for card in library.cards.values():
        problems += check_code(card) + check_safe(card)
        wrong = None if card.core and not card.example else twins.check_example(card, library.cards)
        if wrong:
            problems.append(wrong)
    result = twins.compare(library.cards, count)
    problems += [f"{name}: {what}" for name, what in result["failed"].items()]
    return {"functions": len(library.cards), "twins": len(result["agreed"]), "largest_gap": max(result["agreed"].values(), default=0.0),
            "skipped": result["skipped"], "trials": count, "problems": problems}
