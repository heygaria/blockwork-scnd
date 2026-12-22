"""One isolated engine on one case: evaluate scenarios, find what moves the answer, and work out how much to run."""

import json
import math
import time
from pathlib import Path

import numpy as np

from blockwork_scnd import milp
from blockwork_scnd.contract import ContractError, read_card
from blockwork_scnd.library import fingerprint
from blockwork_scnd.model import EVENT_LEVELS, SUPPLIED, Model
from blockwork_scnd.runtime import Runtime, Values
from blockwork_scnd.year import Year, cheaper

BLOCK_CELLS = 300_000  # numbers in the largest array of one block: small blocks stay in fast memory and spare an 8 GB Mac
KEPT_MEMORY = 120_000_000  # bytes of distances and assignments each worker may hold on to
MOST_NETWORKS = 20_000  # above this, the solver picks which networks are worth running
STRONG = 10  # the best networks whose hubs always reach the sheet
FEW = 60  # with this few networks, every warehouse in the brief is worth testing
SUGGEST_BLOCK = 1_000  # networks looked at together while suggesting
MOST_SAMPLES = 200_000  # beyond this, more samples stop moving the price range
SHARED_EFFECTS = ("detour", "demand")  # effects on every hub-by-place table: scenarios with the same level run together
MATTERS = 0.005  # a number matters when it moves the best answer by half a percent, or changes the winner


class Job:
    """Everything needed to run, read from the engine's own folder: nothing comes from the library any more."""

    def __init__(self, engine_folder: Path, case: dict, rows: list, events: list, rule: str | None = None):
        self.folder, self.source = Path(engine_folder), (case, rows, events)
        lock = json.loads((self.folder / "engine.lock.json").read_text(encoding="utf-8"))
        self.lock, entries, aliases, variables = lock, lock["functions"], lock["aliases"], lock["variables"]
        if rule:  # the same engine, judged by another goal
            other = lock["rules"][rule]
            every = {e["id"]: e for e in (*lock["functions"], *lock["others"])}
            entries, aliases, case = [every[name] for name in other["functions"]], other["aliases"], case | {"goal": rule}
            variables = {n: (lock["variables"] | lock["rule_variables"])[n] for n in other["variables"]}
        cards = []
        for entry in entries:
            folder = self.folder / "functions" / entry["id"]
            if fingerprint(folder) != entry["fingerprint"]:
                raise ContractError(f"{entry['id']} has changed since this engine was isolated. Isolate it again.")
            cards.append(read_card(folder))
        self.runtime = Runtime(cards, aliases, {e["id"]: e["job"] for e in entries})
        self.core_jobs = lock.get("core_jobs", {})
        self.model = Model(case, variables, list(variables), rows, events)
        self.year = Year(self.model, cards, aliases)
        self.gives = {p.name for c in cards for p in c.gives if c.stage == "network"}
        self.rules = case.get("rules", [])
        for limit in self.rules:
            if limit["value"] not in self.gives:
                raise ContractError(f"The custom rule '{limit['name']}' reads {limit['value']}, which this engine does not give.")
        self.heavy = self._heavy(cards)
        # Inputs that may differ between blocks sharing the same heavy numbers and the same detours.
        loose = {n for n in self.model.specs if self.model.factor(n) in self.model.open and self.model.factor(n) not in self.heavy}
        moving = {e for k in self.model.tested_events() for e in self.model.events[k]["effects"] if e not in SHARED_EFFECTS}
        self.changes = frozenset(loose | {f"world_{e}" for e in moving})
        self.scalars: dict = {}
        self.planned: dict | None = None
        self.suggested: dict | None = None
        if self.runtime.stage("place"):
            self._place()

    def _heavy(self, cards: list) -> list:
        """The open numbers behind any table of every hub slot by every place. Scenarios that share them run together,
        so distances and assignments are worked out once and used many times."""
        giver = {p.name: c for c in cards if c.stage == "network" for p in c.gives}
        aliases, seen, found = self.runtime.aliases, set(), set()

        def walk(name):
            while name not in giver and name in aliases:
                name = aliases[name]
            if name in seen:
                return
            seen.add(name)
            if name in giver:
                for port in giver[name].needs:
                    walk(port.name)
            elif name in self.model.specs and self.model.factor(name) in self.model.open:
                found.add(self.model.factor(name))

        for card in cards:
            if card.stage == "network" and any({"j", "i"} <= set(p.axes) for p in card.gives):
                for port in card.needs:
                    walk(port.name)
        return sorted(found)

    # --- Before hubs are chosen: suggested places --------------------------------------------------------------

    def _plain_values(self) -> Values:
        values = Values(self.runtime.aliases)
        model, expected = self.model, self.model.expected()
        for name, array in model.fixed().items():
            values.put(name, SUPPLIED[name], array)
        hubs = model.hubs
        groups = sorted({h.get("belt", h["id"]) for h in hubs})
        excluded, kept = set(model.case.get("exclude", [])), set(model.case.get("must_keep", []))
        values.put("belt_kept", "z", np.array([h["id"] in kept for h in hubs], float))
        values.put("belt_lat", "z", np.array([h["lat"] for h in hubs], float))
        values.put("belt_lon", "z", np.array([h["lon"] for h in hubs], float))
        values.put("belt_allowed", "z", np.array([h.get("belt", h["id"]) not in excluded and h["id"] not in excluded for h in hubs], float))
        values.put("belt_group", "z", np.array([groups.index(h.get("belt", h["id"])) for h in hubs], float))
        for name, array in model.world(expected).items():
            values.put(name, "i" if name == "world_detour" else "", model.in_a_year(array))
        if model.case.get("sales"):
            values.put("sales", "", np.float64(model.sales()))
        for name, array in model.numbers(expected).items():
            spec = model.specs[name]
            if spec.get("every_size"):
                values.put(name, "v", array[0])
            elif spec["scope"] == "one" or spec["scope"] == "truck":
                values.put(name, "", np.float64(array[0, 0]))
            else:
                values.put(name, {"category": "m", "hub": "z", "node": "i"}[spec["scope"]], array[0])
        return values

    def _place(self) -> None:
        values = self._plain_values()
        self.runtime.plain("place", values, self.core_jobs)
        counts, zone = values.get("anchor_count")[1], values.get("anchor_zone")[1] > 0
        lat, lon = values.get("anchor_lat")[1], values.get("anchor_lon")[1]
        blat, blon = values.get("belt_lat")[1], values.get("belt_lon")[1]
        near = (lat[:, None] - blat) ** 2 + ((lon[:, None] - blon) * np.cos(np.radians(lat))[:, None]) ** 2
        allowed = values.get("belt_allowed")[1] > 0
        zone &= allowed
        for a in np.flatnonzero(~zone.any(1)):  # an empty zone falls back to the closest allowed belt
            zone[a, np.argmin(np.where(allowed, near[a], np.inf))] = True
        home = np.where(zone, near, np.inf).argmin(1)
        self._keep_scalars(values)
        if self.runtime.stage("refine"):
            self._swap(values, counts, zone, home)
            self.runtime.plain("refine", values, self.core_jobs)
            self._keep_scalars(values)
        best = np.asarray(values.get("anchor_belt")[1] if "anchor_belt" in values else home, int)
        hubs = self.model.hubs
        self.suggested = {
            "anchors": [{"count": int(counts[a]), "lat": float(lat[a]), "lon": float(lon[a]), "hub": hubs[best[a]]["id"],
                         "zone": [hubs[z]["id"] for z in np.flatnonzero(zone[a])]} for a in range(len(counts))],
            "hubs": sorted({hubs[z]["id"] for z in np.flatnonzero(zone.any(0))}),
        }

    def _keep_scalars(self, values: Values) -> None:
        """Single numbers from the early stages stay available to the later ones."""
        for card in (*self.runtime.stage("place"), *self.runtime.stage("refine")):
            for port in card.gives:
                if port.axes == "" and port.name in values:
                    self.scalars[port.name] = float(values.get(port.name)[1])

    def _swap(self, values: Values, counts, zone, home) -> None:
        """Price each anchor's zone belt by belt, holding the other anchors at home, for the refine stage to read."""
        model = self.model
        out = next(k for k, t in enumerate(model.trucks) if t["job"] == "out")
        inn = next(k for k, t in enumerate(model.trucks) if t["job"] == "in")
        rows, where = [], []
        for a in range(len(counts)):
            mates = [int(home[b]) for b in np.flatnonzero(counts == counts[a]) if b != a]
            for z in np.flatnonzero(zone[a]):
                rows.append((tuple(dict.fromkeys([int(z), *mates])), out, inn))
                where.append((a, z))
        width = max(len(r[0]) for r in rows)
        site = np.array([[*r[0], *[-1] * (width - len(r[0]))] for r in rows], dtype=np.int32)
        networks = {"site": site, "out": np.full(len(rows), out), "in": np.full(len(rows), inn), "n": (site >= 0).sum(1)}
        # Costs alone: the goal may wait for a number the refine stage is about to give.
        wide = self._wide(networks, model.expected(), {}, wanted=("cost_freight", "cost_rent", "cost_fixed"))
        freight, rent = np.full(zone.shape, np.inf), np.full(zone.shape, np.inf)
        for name, table in (("cost_freight", freight), ("cost_rent", rent)):
            cost = np.broadcast_to(wide.get(name)[1], (1, len(rows), 1, 1, 1))[0, :, 0, 0, 0]
            for k, (a, z) in enumerate(where):
                table[a, z] = cost[k]
        one = [k for k, (a, z) in enumerate(where) if counts[a] == counts.min() and z == home[a]][:1]
        fixed = np.broadcast_to(wide.get("cost_fixed")[1], (1, len(rows), 1, 1, 1))[0, one, 0, 0, 0]
        values.put("swap_freight", "az", freight)
        values.put("swap_rent", "az", rent)
        values.put("first_freight", "", np.float64(freight[where[one[0]]]))
        values.put("first_fixed", "", np.float64(fixed[0] / networks["n"][one[0]]))

    def suggest(self) -> dict | None:
        """Hubs worth a person's time: each anchor's zone, plus every hub in the strongest networks at expected numbers.

        A zone looks at one warehouse at a time. The second list catches hubs that only shine beside others."""
        if self.suggested is None or "strong" in self.suggested:
            return self.suggested
        few = self.model.count_networks() <= MOST_NETWORKS
        networks = self.model.networks() if few else milp.pool(self, 2_000, worlds=0)
        size, scenario, rows = len(networks["n"]), self.model.expected(), []
        blocks = [{k: v[start:start + SUGGEST_BLOCK] for k, v in networks.items()} for start in range(0, size, SUGGEST_BLOCK)]
        beside = self.beside(networks, scenario) if self.year.relative else None
        for block in blocks:
            r = self.evaluate(block, scenario, {}, beside=beside)
            rows.append(np.stack([~r["ok"][0], r["objective"][0], r["price"][0]]))
        table = np.concatenate(rows, axis=1)
        best = np.lexsort((np.arange(size), table[2], table[1], table[0]))[:STRONG if size > FEW else size]
        strong = {self.model.hubs[h]["id"] for h in np.unique(networks["site"][best]) if h >= 0}
        self.suggested |= {"strong": sorted(strong), "hubs": sorted(strong | set(self.suggested["hubs"]))}
        return self.suggested

    # --- Scenarios on networks ------------------------------------------------------------------------------------

    def beside(self, networks: dict, scenarios: dict) -> dict | None:
        """Today's values and the cheapest qualifier's, over all these networks, for judging a few of them later."""
        if not self.year.relative:
            return None
        row, found = self.model.today_row(networks), None
        if row is None:
            raise ContractError("Today's network is not among the networks tested. Check today.hubs and the counts in the brief.")
        today = {k: v[row:row + 1] for k, v in networks.items()}
        for start in range(0, len(networks["n"]), SUGGEST_BLOCK):
            block = {k: np.concatenate([today[k], v[start:start + SUGGEST_BLOCK]]) for k, v in networks.items()}
            found = cheaper(found, self._wide(block, scenarios, {}).beside)
        return found

    def _wide(self, networks: dict, scenarios: dict, kept: dict, xp=np, check: bool = False, wanted: tuple = (), beside: dict | None = None) -> Values:
        values = self.model.wide(networks, scenarios)
        values.aliases = self.runtime.aliases
        for name, number in self.scalars.items():
            values.put(name, "", np.full((1, 1, 1, 1, 1), number))
        if xp is not np:
            values.held = {n: (a, xp.array(v.astype(np.float32))) for n, (a, v) in values.held.items()}
        year = self.year.on(networks, beside)
        self.runtime.wide(values, xp, kept, self.changes, check, wanted, year)
        values.beside = year.made | year.given
        return values

    def table(self, values: Values, name: str, shape: tuple) -> np.ndarray:
        return np.broadcast_to(np.asarray(values.get(name)[1])[:, :, 0, 0, 0], shape)

    def _amount(self, values: Values, limit: dict, shape: tuple) -> np.ndarray:
        """What a custom limit measures: a year's total for yearly money, and the worst month for anything else."""
        name = values.real(limit["value"])
        unit = next((p.unit for c in self.runtime.stage("network") for p in c.gives if p.name == name), "")
        if name not in values.monthly or "a year" in unit:
            return self.table(values, name, shape)
        months = np.broadcast_to(np.asarray(values.monthly[name][1])[:, :, 0, 0, 0], (shape[0] * self.year.each, shape[1])).reshape(shape[0], -1, shape[1])
        return months.max(1) if "at_most" in limit else months.min(1)

    def evaluate(self, networks: dict, scenarios: dict, kept: dict, check: bool = False, beside: dict | None = None) -> dict:
        """Best network of each count in every scenario, then the engine's own pick among the counts."""
        shape = (len(scenarios["weight"]), len(networks["n"]))
        values = self._wide(networks, scenarios, kept, check=check, beside=beside)
        objective, price = self.table(values, "objective", shape), self.table(values, "price", shape)
        ok = self.table(values, "hard_ok", shape) > 0
        for limit in self.rules:
            amount = self._amount(values, limit, shape)
            ok = ok & (amount <= limit.get("at_most", np.inf)) & (amount >= limit.get("at_least", -np.inf))
        counts = np.unique(networks["n"])
        best = np.empty((shape[0], len(counts)), dtype=np.int64)
        rows = np.arange(shape[0])
        for k, n in enumerate(counts):
            place = np.flatnonzero(networks["n"] == n)
            part, part_ok = objective[:, place], ok[:, place]
            some = part_ok.any(1)
            part = np.where(part_ok | ~some[:, None], part, np.inf)
            low = part.min(1)
            tied = part <= (low + 1e-12 * np.abs(low))[:, None]
            best[:, k] = place[np.where(tied, price[:, place], np.inf).argmin(1)]
        answers = Values(self.runtime.aliases)
        answers.put("counts", "n", counts[None, :].astype(float))
        pick = rows[:, None]
        for name in (*self.gives, *self.runtime.aliases):
            if name in values and set(values.get(name)[0]) <= {"s", "o"}:
                answers.put("by_count_" + name, "sn", self.table(values, name, shape)[pick, best])
        answers.put("by_count_objective", "sn", objective[pick, best])
        answers.put("by_count_hard_ok", "sn", ok[pick, best].astype(float))
        for name in ("promise_hours", "promise_share", "budget", "today_cost", "count_max", "count_min"):
            if name in values:
                answers.put(name, "", values.get(name)[1][:, :, 0, 0, 0])
        for name, spec in self.model.specs.items():
            if spec["scope"] == "one":
                answers.put(name, "s", values.get(name)[1][:, :, 0, 0, 0])
        for name in self.scalars:
            answers.put(name, "", np.full((1, 1), self.scalars[name]))
        self.runtime.curves(answers, check, self.core_jobs)
        star = np.broadcast_to(answers.get("n_star")[1], (shape[0], 1))[:, 0]
        found = np.isin(star, counts)
        column = np.searchsorted(counts, np.where(found, star, counts[0]))
        winner = np.where(found, best[rows, column], -1)
        return {"counts": counts, "best": best, "star": np.where(found, star, 0).astype(int), "winner": winner,
                "objective": objective, "price": price, "ok": ok, "values": values, "answers": answers}

    def shared_events(self) -> list:
        return [k for k in self.model.tested_events() if set(SHARED_EFFECTS) & set(self.model.events[k]["effects"])]

    def grid(self, factors: list, events: list, start: int = 0, count: int | None = None) -> dict:
        first = {("number", f) for f in self.heavy} | {("event", k) for k in self.shared_events()}
        return self.model.grid(factors, events, start, count, tuple(first))

    def sample(self, count: int, seed: int) -> dict:
        """A spread sample, sorted so neighbours share distances. The order carries no meaning."""
        made = self.model.sample(count, seed, tuple(self.heavy))
        keys = [made["events"][:, k] for k in self.shared_events()] + [made["u"][:, self.model.open.index(n)] for n in self.heavy]
        return cut(made, np.lexsort(keys)) if keys else made

    def blocks(self, networks: dict, count: int) -> int:
        wide = max(len(self.model.nodes), networks["site"].shape[1] * len(self.model.categories))
        return max(1, min(count, BLOCK_CELLS // (len(networks["n"]) * wide * self.year.each)))

    def run_many(self, networks: dict, scenarios: dict, kept: dict | None = None, wanted: tuple = ()):
        """Evaluate scenarios block by block. Yields the scenario numbers of each block with its result, and holds none.

        With `wanted`, only those values are worked out and no network is judged."""
        kept, total = {} if kept is None else kept, len(scenarios["weight"])
        keys = [np.zeros(total, dtype=np.int64)]
        for name in self.heavy:
            k = self.model.open.index(name)
            keys.append(scenarios["levels"][:, k] if scenarios["levels"] is not None else scenarios["u"][:, k])
        for k, event in enumerate(self.model.events):
            if set(SHARED_EFFECTS) & set(event["effects"]):
                keys.append(scenarios["events"][:, k])
        groups, which = np.unique(np.stack([np.asarray(k, float) for k in keys]), axis=1, return_inverse=True)
        which, size = np.ravel(which), self.blocks(networks, total)
        for g in range(groups.shape[1]):
            rows = np.flatnonzero(which == g)
            held = kept.setdefault(tuple(groups[:, g]), {})
            for start in range(0, len(rows), size):
                part = rows[start:start + size]
                # A calendar gives arrays one row per month of each scenario, so blocks of different sizes share nothing.
                mine = kept.setdefault((*groups[:, g], len(part)), {}) if self.year.each > 1 else held
                yield part, {"values": self._wide(networks, cut(scenarios, part), mine, wanted=wanted)} if wanted else self.evaluate(networks, cut(scenarios, part), mine)
            weight = sum(a.nbytes for given in held.values() for a in given.values())
            while len(kept) > 1 and weight * len(kept) > KEPT_MEMORY:
                kept.pop(next(iter(kept)))  # the oldest goes first; neighbours need the newest

    # --- What moves the answer ---------------------------------------------------------------------------------------

    def screen(self, networks: dict) -> dict:
        """Move one number at a time to its ends, and one disruption at a time to each level."""
        model = self.model
        moves = [("number", name, side) for name in model.open for side in (0, 2)]
        moves += [("event", k, level) for k in model.tested_events() for level in model.event_levels(k)]
        base = model.expected()
        levels = np.repeat(base["levels"], len(moves) + 1, 0)
        events = np.repeat(base["events"], len(moves) + 1, 0)
        for row, (kind, what, to) in enumerate(moves, 1):
            if kind == "number":
                levels[row, model.open.index(what)] = to
            else:
                events[row, what] = to
        scenarios = {"levels": levels, "u": None, "events": events, "weight": np.ones(len(moves) + 1)}
        goal, cost = np.empty(len(moves) + 1), np.empty(len(moves) + 1)
        winner, star = np.empty(len(moves) + 1, dtype=int), np.empty(len(moves) + 1, dtype=int)
        for part, r in self.run_many(networks, scenarios):
            line = np.arange(len(part))
            pick = np.where(r["winner"] >= 0, r["winner"], np.where(r["ok"], r["objective"], r["objective"] + 1e30).argmin(1))
            goal[part], cost[part] = r["objective"][line, pick], r["price"][line, pick]
            winner[part], star[part] = r["winner"], r["star"]
        out = {}
        for row, (kind, what, to) in enumerate(moves, 1):
            name = what if kind == "number" else model.events[what]["id"]
            entry = out.setdefault((kind, name), {"kind": kind, "name": name, "ends": {}, "flips": False, "index": what if kind == "event" else None})
            entry["ends"][str(to)] = {"goal": float(goal[row]), "price": float(cost[row]), "count": int(star[row])}
            entry["flips"] |= bool(winner[row] != winner[0])
        for entry in out.values():
            spread = [e["price"] for e in entry["ends"].values()] + [float(cost[0])]
            entry["swing"] = (max(spread) - min(spread)) / abs(float(cost[0]) or 1.0)
            lifts = [e["goal"] for e in entry["ends"].values()] + [float(goal[0])]
            entry["goal_swing"] = (max(lifts) - min(lifts)) / abs(float(goal[0]) or 1.0)
        rows = sorted(out.values(), key=lambda e: (-e["swing"], -e["goal_swing"], str(e["name"])))
        return {"rows": rows, "price": float(cost[0]), "count": int(star[0]), "winner": int(winner[0])}

    def endings(self, screen: dict, chosen: dict | None = None) -> dict:
        """Best, expected and worst. Disruptions follow the presets; numbers lean the way that helps or hurts the goal."""
        model, out = self.model, {}
        ends = {r["name"]: r["ends"] for r in screen["rows"] if r["kind"] == "number"}
        for label in ("best", "expected", "worst"):
            scenario = model.expected()
            for name, sides in ends.items():
                low, high = sides["0"], sides["2"]
                good = 0 if (low["goal"], low["price"]) <= (high["goal"], high["price"]) else 2
                scenario["levels"][0, model.open.index(name)] = {"best": good, "expected": 1, "worst": 2 - good}[label]
            for k, event in enumerate(model.events):
                levels = model.event_levels(k)
                setting = (chosen or {}).get(label, {}).get(event["id"])
                if len(levels) > 1:
                    if setting in EVENT_LEVELS:
                        scenario["events"][0, k] = EVENT_LEVELS.index(setting)
                    elif label != "expected":
                        scenario["events"][0, k] = min(levels) if label == "best" else max(levels)
            out[label] = scenario
        return out

    # --- How much to run ------------------------------------------------------------------------------------------------

    def speed(self, networks: dict) -> dict:
        """Time on one core of this machine: for each scenario, for each block, and for each new set of distances."""
        size = max(2, self.blocks(networks, 10**9))
        self.evaluate(networks, self.model.sample(2, 1), {}, check=True)
        many = self.model.sample(size, 1, tuple(self.heavy)) if self.model.open else cut(self.model.expected(), np.zeros(size, dtype=int))
        for name in self.heavy:
            many["u"][:, self.model.open.index(name)] = 0.5
        shared = self.shared_events()
        many["events"][:, shared] = many["events"][:1, shared]
        one, times = cut(many, slice(0, 1)), {"fresh": [], "one": [], "many": []}
        for _ in range(5):
            kept: dict = {}
            wide: dict = {} if self.year.each > 1 else kept  # with a calendar, blocks of different sizes share nothing
            if self.year.each > 1:
                self.evaluate(networks, many, wide)
            for name, scenarios in (("fresh", one), ("one", one), ("many", many), ("one", one), ("many", many)):
                began = time.perf_counter()
                self.evaluate(networks, scenarios, wide if name == "many" else kept)
                times[name].append(time.perf_counter() - began)
        fresh, single, whole = (float(np.median(times[k])) for k in ("fresh", "one", "many"))
        each = max((whole - single) / (size - 1), 1e-9)
        return {"size": size, "scenario": each, "block": max(single - each, 0.0), "group": max(fresh - single, 0.0)}

    def seconds(self, speed: dict, scenarios: int, groups: int, workers: int) -> float:
        blocks = scenarios / speed["size"] + groups / 2  # a group's last block is rarely full
        alone = scenarios * speed["scenario"] + blocks * speed["block"] + groups * speed["group"]
        return alone / max(1.0, workers * 0.8)

    def groups(self, factors: list, events: list, step: int) -> int:
        """How many different sets of distances a run meets."""
        return math.prod([step for f in self.heavy if f in factors] + [len(self.model.event_levels(k)) for k in self.shared_events() if k in events])

    def networks(self, quick: bool = False) -> tuple[dict, dict]:
        """All networks when they fit; otherwise the ones the solver finds in many different worlds.

        A quick look, for comparing engines, asks the solver about the expected world alone."""
        exact = self.model.count_networks()
        if exact == 0:
            raise ContractError("No network fits: the counts, the must-keep hubs and the hub list disagree.")
        if exact <= MOST_NETWORKS:
            networks = self.model.networks()
            if self.year.relative and self.model.today_row(networks) is None:
                raise ContractError("Today's network breaks one of the brief's own rules, so nothing can be compared with it. Check today.hubs, exclude and must_keep.")
            return networks, {"possible": exact, "tested": exact, "by": "all"}
        pool = milp.pool(self, MOST_NETWORKS // 5, worlds=0 if quick else milp.WORLDS)
        return pool, {"possible": exact, "tested": len(pool["n"]), "by": "solver"}

    def plan(self, minutes: float, workers: int, seed: int = 42) -> dict:
        """Exact counts for everything, and the largest honest run that fits the time."""
        networks, about = self.networks()
        self.planned = networks
        screen = self.screen(networks)
        speed = self.speed(networks)
        budget = minutes * 60
        tested_events = self.model.tested_events()
        event_ways = math.prod(len(self.model.event_levels(k)) for k in tested_events)
        everything = 3 ** len(self.model.open) * event_ways
        moving = [r["name"] for r in screen["rows"] if r["kind"] == "number" and (r["flips"] or r["swing"] >= MATTERS or r["goal_swing"] >= MATTERS)]

        def fits(factors):
            count = 3 ** len(factors) * event_ways
            return count <= 10**9 and self.seconds(speed, count, self.groups(factors, tested_events, 3), workers) <= budget

        if fits(self.model.open):
            mode, factors = "every", list(self.model.open)
        elif fits(moving):
            mode, factors = "every", moving
        else:
            mode, factors = "sample", list(self.model.open)
        if mode == "every":
            scenarios, groups = 3 ** len(factors) * event_ways, self.groups(factors, tested_events, 3)
        else:
            groups = self.groups(factors, tested_events, 5)
            scenarios = MOST_SAMPLES
            while scenarios > 500 and self.seconds(speed, scenarios, min(groups, scenarios), workers) > budget:
                scenarios = int(scenarios * 0.9)
            groups = min(groups, scenarios)
        functions = sum(c.stage in ("network", "answer") for c in self.runtime.cards)
        tests = scenarios * len(networks["n"])
        return {
            "mode": mode, "factors": factors, "events": tested_events, "held": [n for n in self.model.open if n not in factors],
            "scenarios": scenarios, "networks": about, "tests": tests, "calculations": tests * functions, "functions": functions,
            "everything": {"scenarios": str(everything), "tests": str(everything * about["possible"]), "open_numbers": len(self.model.open),
                           "open_disruptions": len(tested_events)},
            "seconds": self.seconds(speed, scenarios, groups, workers), "groups": groups, "speed": speed, "workers": workers, "minutes": minutes, "seed": seed, "screen": screen,
        }


def cut(scenarios: dict, rows) -> dict:
    return {k: (None if v is None else v[rows]) for k, v in scenarios.items()}
