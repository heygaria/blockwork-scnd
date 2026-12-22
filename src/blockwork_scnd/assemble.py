"""Build engines from the library: rules remove what cannot fit, the chooser scores what can, 20 engines come out.

Order is worked out, never guessed: a function runs once everything it needs exists.
"""

import hashlib
import heapq
import json
import math
from dataclasses import dataclass, field

from blockwork_scnd.contract import BESIDE, ContractError, base_name, rule_holds
from blockwork_scnd.library import Library

STAGE_ORDER = ("tool", "place", "refine", "network", "answer", "report")
# What the skeleton must receive from any engine, whoever wrote its functions.
MUST_GIVE = {
    "network": ("price", "objective", "hard_ok", "area_site"),
    "answer": ("n_star", "tie"),
}


@dataclass
class Engine:
    """One set of functions that fits together, in the order they run."""

    functions: list
    aliases: dict
    choices: dict
    score: float
    variables: list
    reasons: list = field(default_factory=list)

    @property
    def id(self) -> str:
        key = json.dumps([sorted(self.functions), sorted(self.aliases.items())])
        return "ENG-" + hashlib.sha256(key.encode()).hexdigest()[:8].upper()


def fits(card, library: Library, facts: dict) -> bool:
    """A variant fits when its tags match the case; any function fits when its rule holds."""
    for tag, wanted in card.tags.items():
        have = facts.get(tag)
        wanted = wanted if isinstance(wanted, list) else [wanted]
        if not (set(have) & set(wanted) if isinstance(have, (list, tuple, set)) else have in wanted):
            return False
    rule = card.when or (library.cards[card.core].when if card.core else None)
    return rule_holds(rule, facts, card.id)


def questions(library: Library, facts: dict) -> tuple[list, list]:
    """Functions every engine carries, and the real choices: each a job with two or more allowed answers."""
    jobs: dict[str, list] = {}
    for card in library.cards.values():
        if fits(card, library, facts):
            jobs.setdefault(library.job(card), []).append(card)
    fixed, open_jobs = [], []
    for job, cards in sorted(jobs.items()):
        cards.sort(key=lambda c: c.id)
        base = library.cards[cards[0].core] if cards[0].core else cards[0]
        options = {
            c.id: {"does": f"{c.name}. {c.does}", "points": list(c.points), "card": c} for c in cards
        }
        if base.is_switch:
            options["leave out"] = {"does": f"Leave this step out. {base.if_left_out}".strip(), "points": [], "card": None}
        if len(options) == 1:
            fixed.append(cards[0])
        else:
            open_jobs.append({"job": job, "question": f"Which option should do this job: {base.name.lower()}?", "options": options})
    return fixed, open_jobs


def order(library: Library, cards: list, supplied: set, facts: dict) -> tuple[list, dict, list]:
    """Run order, stand-ins for switched-off steps, and the numbers the sheet must supply."""
    chosen = {c.id: c for c in cards}
    giver, aliases = {}, {}
    for card in (c for c in cards if c.stage != "tool"):
        for port in card.gives:
            if port.name in giver:
                raise ContractError(f"{card.id} and {giver[port.name].id} both give {port.name}")
            giver[port.name] = card
    jobs = {library.job(c) for c in cards}
    for card in library.cards.values():
        if card.is_switch and not card.core and library.job(card) not in jobs:
            for given, stand_in in card.when_off.items():
                if given not in giver and stand_in is not None:
                    aliases[given] = stand_in
    variables, missing = set(), []

    def source(name):
        seen = []
        while name in aliases and name not in giver:
            seen.append(name)
            name = aliases[name]
            if name in seen:
                raise ContractError(f"stand-ins go in a circle: {' → '.join([*seen, name])}")
        return name

    needs = {}
    for card in cards:
        needs[card.id] = set()
        for port in card.needs if card.stage != "tool" else ():
            by_count = card.stage in ("answer", "report") and port.name.startswith("by_count_")
            beside = card.stage == "network" and port.name.startswith(BESIDE)
            name = source(base_name(port.name) if by_count or beside else port.name)
            if port.name.startswith("lowest_") and beside:  # the cheapest qualifier needs prices, and a function that says who qualifies
                for other in ("price", "qualifies"):
                    if other in giver:
                        needs[card.id].add(giver[other].id)
                    else:
                        missing.append(f"{card.id} needs {port.name}, and nothing gives {other}")
            if by_count and name in giver and giver[name].stage != "network":
                raise ContractError(f"{card.id}: {port.name} must come from the network stage")
            if name in giver:
                if name not in {p.name for p in card.gives}:
                    needs[card.id].add(giver[name].id)
            elif not by_count and not beside and name in library.variables:
                variables.add(name)
            elif name not in supplied and not port.optional:
                missing.append(f"{card.id} needs {name}, which nothing gives")
        for used in card.uses:
            place = next((c.id for c in cards if library.job(c) == library.job(library.cards[used])), None)
            if place is None:
                missing.append(f"{card.id} uses {used}, which this engine leaves out")
    if missing:
        raise ContractError("; ".join(sorted(missing)))
    for stage, names in MUST_GIVE.items():
        for name in names:
            if source(name) not in giver:
                raise ContractError(f"the engine gives no {name}, which the frame needs at the {stage} stage")
    rank = {c.id: (STAGE_ORDER.index(c.stage), c.id) for c in cards}
    done, out = set(), []
    waiting = sorted(chosen, key=rank.get)
    while waiting:
        ready = next((x for x in waiting if needs[x] <= done), None)
        if ready is None:
            raise ContractError(f"these functions wait for each other: {', '.join(waiting)}")
        waiting.remove(ready)
        done.add(ready)
        out.append(ready)
    ranks = [STAGE_ORDER.index(chosen[x].stage) for x in out]
    if ranks != sorted(ranks):
        late = next(x for k, x in enumerate(out) if k and ranks[k] < ranks[k - 1])
        raise ContractError(f"{late} needs something that only exists at a later stage")
    return out, aliases, sorted(variables)


def best_combinations(open_jobs: list, answers: list, want: int):
    """Combinations of one answer per job, best first, without listing them all."""
    ranked = [sorted(a["shares"].items(), key=lambda kv: (-kv[1], kv[0])) for a in answers]

    def cost(picks):
        return -sum(math.log(max(ranked[k][p][1], 1e-12)) for k, p in enumerate(picks))

    start = (0,) * len(ranked)
    heap, seen = [(cost(start), start)], {start}
    while heap and want > 0:
        value, picks = heapq.heappop(heap)
        want -= 1
        yield math.exp(-value), {open_jobs[k]["job"]: ranked[k][p][0] for k, p in enumerate(picks)}
        for k in range(len(picks)):
            if picks[k] + 1 < len(ranked[k]):
                after = picks[:k] + (picks[k] + 1,) + picks[k + 1:]
                if after not in seen:
                    seen.add(after)
                    heapq.heappush(heap, (cost(after), after))


def without_idle_helpers(cards: list, library: Library) -> list:
    """Helpers and tools join only when another function needs what they give, or calls them."""
    while True:
        wanted = {base_name(p.name) for c in cards for p in c.needs if c.stage != "tool"}
        called = {library.job(library.cards[u]) for c in cards for u in c.uses}
        kept = [c for c in cards if library.job(c) in called or (c.stage != "tool" and (not c.helper or wanted & {p.name for p in c.gives}))]
        if len(kept) == len(cards):
            return kept
        cards = kept


def assemble(library: Library, facts: dict, supplied: set, chooser, count: int = 20) -> dict:
    """Up to `count` different engines that all pass the frame's rules, most fitting first."""
    fixed, open_jobs = questions(library, facts)
    answers = [chooser.ask(q["question"], q["options"], facts) for q in open_jobs]
    engines, refused, seen = [], [], set()
    for score, picks in best_combinations(open_jobs, answers, count * 50):
        cards = list(fixed)
        for question in open_jobs:
            card = question["options"][picks[question["job"]]]["card"]
            if card is not None:
                cards.append(card)
        cards = without_idle_helpers(cards, library)
        try:
            run_order, aliases, variables = order(library, cards, supplied, facts)
        except ContractError as error:
            refused.append({"choices": picks, "why": str(error)})
            continue
        reasons = [why for question, answer in zip(open_jobs, answers, strict=True)
                   for why in answer["reasons"].get(picks[question["job"]], [])]
        engine = Engine(run_order, aliases, picks, score, variables, reasons)
        if engine.id not in seen:
            seen.add(engine.id)
            engines.append(engine)
        if len(engines) == count:
            break
    if not engines:
        why = refused[0]["why"] if refused else "no function in the library fits this brief"
        raise ContractError(f"no engine fits: {why}")
    possible = math.prod(len(q["options"]) for q in open_jobs)
    decided = [{"job": q["job"], "question": q["question"], "by": a["by"], "shares": a["shares"], "note": a.get("note")}
               for q, a in zip(open_jobs, answers, strict=True)]
    return {"engines": engines, "possible": possible, "refused": refused, "decisions": decided}


def judged_by(library: Library, engine, facts: dict, supplied: set) -> dict | None:
    """The same engine with another goal in place of its own, or None when the library has no function for that goal."""
    fixed, open_jobs = questions(library, facts)
    cards = list(fixed)
    for question in open_jobs:
        options = question["options"]
        pick = engine.choices.get(question["job"])
        card = options[pick if pick in options else min(options)]["card"]
        if card is not None:
            cards.append(card)
    try:
        run_order, aliases, variables = order(library, without_idle_helpers(cards, library), supplied, facts)
    except ContractError:
        return None
    return {"functions": run_order, "aliases": aliases, "variables": variables}
