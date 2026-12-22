"""One case: the brief, the network, the checked numbers and the disruptions, turned into arrays an engine can run."""

import itertools
import math

import numpy as np

from blockwork_scnd.contract import ContractError
from blockwork_scnd.runtime import Values, full

GOALS = {
    "cheapest": "lowest yearly cost",
    "reach": "most customers inside the promise",
    "fastest": "shortest delivery time",
    "shortest": "least distance driven",
}
LEVELS = ("low", "expected", "high")
LEVEL_WEIGHTS = (0.3, 0.4, 0.3)  # low and high read as 1-in-10 ends (Swanson's rule)
EVENT_LEVELS = ("off", "good", "mid", "worst")
EFFECTS = {  # what a disruption may change, and the value that changes nothing
    "detour": 1.0, "delay_days": 0.0, "freight": 1.0, "wage": 1.0, "rent": 1.0, "speed": 1.0, "demand": 1.0,
}
SUPPLIED = {  # what the frame hands to any engine, with the axes of each
    "node_lat": "i", "node_lon": "i", "is_customer": "i", "trips": "i", "backhaul": "i", "tonnes_per_trip": "i",
    "orders": "i", "order_weight": "i", "volume": "im", "unit_kg": "m", "unit_m3": "m", "is_slow": "m", "max_stack": "m",
    "from_warehouse": "i", "to_warehouse": "i",
    "site_lat": "oj", "site_lon": "oj", "is_open": "oj", "n_sites": "o",
    "promise_hours": "", "promise_share": "", "budget": "", "today_cost": "", "today_distance": "",
    "count_min": "", "count_max": "",
    "belt_lat": "z", "belt_lon": "z", "belt_allowed": "z", "belt_group": "z", "belt_kept": "z",
    "world_detour": "si", "world_delay_days": "s", "world_freight": "s", "world_wage": "s", "world_rent": "s",
    "world_speed": "s", "world_demand": "s",
}
CURVES = {  # what the frame hands to the answer stage once the best network of each count is known
    "counts": "n", "curve_objective": "sn", "curve_hard_ok": "sn",
}


def facts_of(case: dict) -> dict:
    """The facts that rules and the decision model may read. No client name, place or rate is among them."""
    categories = case["categories"]
    facts = {
        "goal": case["goal"],
        "has_promise": bool(case.get("promise")),
        "has_budget": bool(case.get("budget")),
        "promise_hours": (case.get("promise") or {}).get("hours"),
        "n_max": case["counts"]["max"],
        "many_counts": case["counts"]["max"] >= 2,
        "has_slow": any(c.get("slow") for c in categories),
        "has_sources": any(n["kind"] != "customer" for n in case["nodes"]),
        "many_sources": sum(n["kind"] != "customer" for n in case["nodes"]) >= 2,
        "customers": sum(n["kind"] == "customer" for n in case["nodes"]),
        "explore": bool(case.get("explore")), "has_today": (case.get("today") or {}).get("cost") is not None,
        "has_orders": all(n.get("orders") for n in case["nodes"] if n["kind"] == "customer"),
        "holds_stock": True, "has_variability": False, "dock_model": False, "has_rates": True,
        "industry": "general", "region": "any", "temperature": "ambient",
    }
    facts.update(case.get("facts", {}))
    return facts


def check_case(case: dict) -> list[str]:
    """Plain messages for everything that would stop this case."""
    problems = []
    for key in ("title", "goal", "counts", "categories", "nodes", "hubs", "trucks"):
        if key not in case:
            problems.append(f"The brief has no {key}.")
    if problems:
        return problems
    if case["goal"] not in GOALS:
        problems.append(f"The goal must be one of: {', '.join(GOALS)}.")
    low, high = case["counts"].get("min", 1), case["counts"]["max"]
    if not 1 <= low <= high <= 8:
        problems.append("Warehouse counts must rise from 1 to at most 8.")
    if case["goal"] == "reach" and not (case.get("promise") and case.get("budget")):
        problems.append("The goal 'reach' needs a delivery promise and a budget.")
    ids = [h["id"] for h in case["hubs"]]
    for name, rows in (("hub", case["hubs"]), ("place", case["nodes"]), ("truck", case["trucks"]), ("category", case["categories"])):
        seen = [r["id"] for r in rows]
        for x in sorted({x for x in seen if seen.count(x) > 1}):
            problems.append(f"The {name} {x} appears twice.")
    for hub in case.get("must_keep", []):
        if hub not in ids:
            problems.append(f"The must-keep hub {hub} is missing from the hub list.")
    if len(case.get("must_keep", [])) > high:
        problems.append("More hubs must stay than the largest count allows.")
    if not any(n["kind"] == "customer" for n in case["nodes"]):
        problems.append("The case has no customers.")
    for job in ("in", "out"):
        if not any(t["job"] == job for t in case["trucks"]):
            problems.append(f"The case has no truck for the {'inbound' if job == 'in' else 'outbound'} job.")
    for node in case["nodes"]:
        if not (-90 <= node["lat"] <= 90 and -180 <= node["lon"] <= 180):
            problems.append(f"{node['name']} has an impossible position.")
        if node.get("trips", 0) <= 0:
            problems.append(f"{node['name']} has no trips a year.")
    return problems


class Model:
    """Arrays for one case and one engine, from checked sheet rows."""

    def __init__(self, case: dict, library_variables: dict, names: list, rows: list, events: list):
        self.case, self.names = case, names
        self.specs = {n: library_variables[n] for n in names}
        self.rows = rows
        self.events = [e for e in events if e.get("use", "Use") == "Use"]
        cut = {(r["variable"], r["item"]) for r in rows if r["use"] == "Ignore"}
        self.hubs = [h for h in case["hubs"] if ("hub", h["id"]) not in cut]
        self.trucks = [t for t in case["trucks"] if ("truck", t["id"]) not in cut]
        self.nodes, self.categories = case["nodes"], case["categories"]
        lost = [h for h in case.get("must_keep", []) if h not in {x["id"] for x in self.hubs}]
        if lost:
            raise ContractError(f"The brief keeps {', '.join(lost)}, and the sheet ignores it. Change one of them.")
        for job, word in (("in", "inbound"), ("out", "outbound")):
            if not any(t["job"] == job for t in self.trucks):
                raise ContractError(f"Every {word} truck is ignored. Keep at least one.")
        if not self.hubs:
            raise ContractError("Every hub is ignored. Keep at least one.")
        self._read_numbers()

    def items(self, spec: dict) -> list:
        scope = spec["scope"]
        if scope == "one":
            return ["all"]
        if scope == "truck":
            return [t["id"] for t in self.trucks if t["job"] == spec["job"]]
        return [x["id"] for x in {"category": self.categories, "hub": self.hubs, "node": self.nodes}[scope]]

    def factor(self, name: str) -> str:
        """Numbers in one group move together, as one thing to test."""
        return self.specs[name].get("group", name)

    def label(self, factor: str) -> str:
        spec = self.specs.get(factor) or next(s for s in self.specs.values() if s.get("group") == factor)
        return spec.get("group_label", spec["label"]) if spec.get("group") == factor else spec["label"]

    def _read_numbers(self) -> None:
        held = {(r["variable"], r["item"]): r for r in self.rows}
        self.bands, self.open = {}, []
        for name in self.names:
            spec = self.specs[name]
            band, is_open = [], False
            for item in self.items(spec):
                row = held.get((name, item))
                if row is None:
                    raise ContractError(f"The sheet has no row for {spec['label']} ({item}).")
                if row["use"] == "Ignore":
                    band.append([float(spec["ignore"])] * 3)
                elif row["yours"] is not None:
                    band.append([float(row["yours"])] * 3)
                else:
                    band.append([float(row[k]) for k in LEVELS])
                    is_open |= row["low"] < row["high"]
            self.bands[name] = np.array(band).T  # level by item
            if is_open and self.factor(name) not in self.open:
                self.open.append(self.factor(name))

    # --- Networks -----------------------------------------------------------------------------------------

    def networks(self, most: int | None = None):
        """Every network the case allows: hub sets within the count, one sub-belt per belt, each truck choice."""
        low, high = self.case["counts"].get("min", 1), self.case["counts"]["max"]
        ids = [h["id"] for h in self.hubs]
        keep = {ids.index(h) for h in self.case.get("must_keep", [])}
        belts = [h.get("belt", h["id"]) for h in self.hubs]
        outs = [k for k, t in enumerate(self.trucks) if t["job"] == "out"]
        ins = [k for k, t in enumerate(self.trucks) if t["job"] == "in"]
        rows = []
        for n in range(max(low, len(keep)), high + 1):
            for combo in itertools.combinations(range(len(ids)), n):
                if not keep <= set(combo) or len({belts[k] for k in combo}) < n:
                    continue
                for a, b in itertools.product(outs, ins):
                    rows.append((combo, a, b))
                    if most and len(rows) > most:
                        return None
        if not rows:
            raise ContractError("No network fits: the counts, the must-keep hubs and the hub list disagree.")
        return self.pack_networks(rows)

    def pack_networks(self, rows: list) -> dict:
        rows = sorted(set(rows), key=lambda r: (len(r[0]), r))
        width = max(len(r[0]) for r in rows)
        site = np.full((len(rows), width), -1, dtype=np.int32)
        for k, (combo, _, _) in enumerate(rows):
            site[k, :len(combo)] = combo
        return {"site": site, "out": np.array([r[1] for r in rows]), "in": np.array([r[2] for r in rows]),
                "n": (site >= 0).sum(1)}

    def count_networks(self) -> int:
        """The exact number of networks, without listing them."""
        low, high = self.case["counts"].get("min", 1), self.case["counts"]["max"]
        keep = set(self.case.get("must_keep", []))
        sizes, kept_belts = {}, []
        for h in self.hubs:
            belt = h.get("belt", h["id"])
            sizes[belt] = sizes.get(belt, 0) + 1
            if h["id"] in keep:
                kept_belts.append(belt)
        if len(set(kept_belts)) < len(kept_belts):
            return 0
        ways = [1] + [0] * high
        for belt, size in sizes.items():
            if belt in kept_belts:
                continue
            for n in range(high, 0, -1):
                ways[n] += ways[n - 1] * size
        total = sum(ways[n - len(kept_belts)] for n in range(max(low, len(kept_belts)), high + 1))
        return total * sum(t["job"] == "out" for t in self.trucks) * sum(t["job"] == "in" for t in self.trucks)

    # --- Scenarios ----------------------------------------------------------------------------------------

    def grid(self, factors: list, events: list, start: int = 0, count: int | None = None, first: tuple = ()) -> dict:
        """Scenarios `start` to `start + count` of every combination of the tested numbers and disruptions.

        Whatever `first` names changes slowest, so neighbouring scenarios share it."""
        axes = [("number", f) for f in factors] + [("event", e) for e in events]
        axes.sort(key=lambda a: a not in first)
        sizes = [3 if kind == "number" else len(self.event_levels(what)) for kind, what in axes]
        total = math.prod(sizes)
        count = total - start if count is None else min(count, total - start)
        index = np.arange(start, start + count, dtype=np.int64)
        digits = []
        for size in reversed(sizes):
            digits.append(index % size)
            index = index // size
        digits.reverse()
        levels = np.ones((count, len(self.open)), dtype=np.int8)
        weight = np.ones(count)
        states = self.set_events(count)
        for k, (kind, event) in enumerate(axes):
            if kind == "number":
                levels[:, self.open.index(event)] = digits[k]
                weight *= np.array(LEVEL_WEIGHTS)[digits[k]]
                continue
            allowed = self.event_levels(event)
            chance = np.array([self.events[event]["likelihood"][EVENT_LEVELS[x]] for x in allowed])
            states[:, event] = np.array(allowed)[digits[k]]
            weight *= (chance / chance.sum())[digits[k]]
        return {"levels": levels, "u": None, "events": states, "weight": weight}

    def sample(self, count: int, seed: int, steps: tuple = ()) -> dict:
        """A spread sample (Latin hypercube): every open number moves, disruptions come up as often as their likelihood.

        Numbers named in `steps` move in five even steps, so scenarios can share the slow parts of the work."""
        rng = np.random.default_rng(seed)
        tested = self.tested_events()
        cells = np.empty((count, len(self.open) + len(tested)))
        for k in range(cells.shape[1]):
            cells[:, k] = (rng.permutation(count) + rng.random(count)) / count
        for name in steps:
            k = self.open.index(name)
            cells[:, k] = (np.floor(cells[:, k] * 5) + 0.5) / 5
        states = self.set_events(count)
        for k, event in enumerate(tested):
            allowed = self.event_levels(event)
            chance = np.array([self.events[event]["likelihood"][EVENT_LEVELS[x]] for x in allowed])
            edges = np.cumsum(chance / chance.sum())[:-1]
            states[:, event] = np.array(allowed)[np.searchsorted(edges, cells[:, len(self.open) + k], side="right")]
        return {"levels": None, "u": cells[:, :len(self.open)], "events": states, "weight": np.full(count, 1.0 / count)}

    def event_levels(self, k: int) -> list:
        """A disruption held at one level has one; one left to test runs every level with a likelihood above zero."""
        setting = self.events[k].get("setting", "test")
        if setting != "test":
            return [EVENT_LEVELS.index(setting)]
        return [x for x, name in enumerate(EVENT_LEVELS) if self.events[k]["likelihood"][name] > 0]

    def tested_events(self) -> list:
        return [k for k in range(len(self.events)) if len(self.event_levels(k)) > 1]

    def set_events(self, count: int) -> np.ndarray:
        states = np.zeros((count, len(self.events)), dtype=np.int8)
        for k in range(len(self.events)):
            allowed = self.event_levels(k)
            chance = [self.events[k]["likelihood"][EVENT_LEVELS[x]] for x in allowed]
            states[:, k] = allowed[int(np.argmax(chance))]
        return states

    def expected(self) -> dict:
        return {"levels": np.ones((1, len(self.open)), dtype=np.int8), "u": None, "events": self.set_events(1), "weight": np.ones(1)}

    # --- Arrays -------------------------------------------------------------------------------------------

    def numbers(self, scenarios: dict) -> dict:
        """Each number as scenario by item, or one row when no scenario changes it."""
        out = {}
        for name in self.names:
            band = self.bands[name]
            if self.factor(name) not in self.open:
                out[name] = band[1:2]
                continue
            k = self.open.index(self.factor(name))
            if scenarios["levels"] is not None:
                level = scenarios["levels"][:, k]
                out[name] = band[level[:1]] if (level == level[0]).all() else band[level]
            else:  # between the 1-in-10 ends, read straight across; beyond them, hold the end
                u = scenarios["u"][:, k]
                u = np.clip(u[:1] if (u == u[0]).all() else u, 0.1, 0.9)[:, None]
                out[name] = np.where(u < 0.5, band[0] + (band[1] - band[0]) * (u - 0.1) / 0.4, band[1] + (band[2] - band[1]) * (u - 0.5) / 0.4)
        return out

    def world(self, scenarios: dict) -> dict:
        """What the disruptions do in each scenario. Effects of several disruptions multiply; days add."""
        states = scenarios["events"]
        size, out = len(states), {}
        for effect, neutral in EFFECTS.items():
            total = np.full((size, len(self.nodes)) if effect == "detour" else (size,), neutral)
            for k, event in enumerate(self.events):
                if effect not in event["effects"]:
                    continue
                values = np.array([neutral, *event["effects"][effect]])[states[:, k]]
                if effect == "detour":
                    touched = self._touched(event)
                    total[:, touched] *= values[:, None]
                elif effect == "delay_days":
                    total += values
                else:
                    total *= values
            name = f"world_{effect}"
            out[name] = total[:1] if (total == total[:1]).all() else total
        return out

    def _touched(self, event: dict) -> np.ndarray:
        where = event.get("applies", {})
        regions, sides = where.get("regions"), where.get("sides", ["in", "out"])
        return np.array([(regions is None or n["region"] in regions)
                         and (("out" in sides) if n["kind"] == "customer" else ("in" in sides)) for n in self.nodes])

    def fixed(self) -> dict:
        """Everything about the case that no scenario changes, by name."""
        case = self.case
        volume = np.array([[n.get("volume", {}).get(c["id"], 0.0) for c in self.categories] for n in self.nodes], float)
        trips = np.array([n["trips"] for n in self.nodes], float)
        customer = np.array([n["kind"] == "customer" for n in self.nodes], float)
        promise = case.get("promise") or {}
        orders = np.array([float(n.get("orders") or 0) for n in self.nodes])
        by_orders = bool((orders[customer > 0] > 0).all())  # orders and trips never mix in one sum
        out = {
            "order_weight": (orders if by_orders else trips) * customer,
            "node_lat": np.array([n["lat"] for n in self.nodes], float), "node_lon": np.array([n["lon"] for n in self.nodes], float),
            "is_customer": customer, "trips": trips, "volume": volume, "tonnes_per_trip": volume.sum(1) / trips,
            "backhaul": np.array([bool(n.get("backhaul")) for n in self.nodes], float),
            "orders": orders,
            "from_warehouse": customer, "to_warehouse": 1.0 - customer,
            "unit_kg": np.array([c["unit_kg"] for c in self.categories], float),
            "unit_m3": np.array([c["unit_m3"] for c in self.categories], float),
            "is_slow": np.array([bool(c.get("slow")) for c in self.categories], float),
            "max_stack": np.array([c.get("max_stack", 99) for c in self.categories], float),
            "count_min": np.float64(case["counts"].get("min", 1)), "count_max": np.float64(case["counts"]["max"]),
        }
        for name, value in (("promise_hours", promise.get("hours")), ("promise_share", promise.get("share")), ("budget", case.get("budget")),
                            ("today_cost", (case.get("today") or {}).get("cost"))):
            if value is not None:
                out[name] = np.float64(value)
        return out

    def wide(self, networks: dict, scenarios: dict) -> Values:
        """The network stage's inputs, all with five axes."""
        values = Values()
        site = networks["site"]
        is_open = site >= 0
        safe = np.where(is_open, site, 0)
        for name, array in self.fixed().items():
            values.put(name, SUPPLIED[name], full(np.asarray(array), SUPPLIED[name]))
        lat, lon = (np.array([h[k] for h in self.hubs], float) for k in ("lat", "lon"))
        for name, array in (("site_lat", lat[safe]), ("site_lon", lon[safe]), ("is_open", is_open.astype(float))):
            values.put(name, "oj", full(array, "oj"))
        values.put("n_sites", "o", full(networks["n"].astype(float), "o"))
        for name, array in self.world(scenarios).items():
            axes = "si" if name == "world_detour" else "s"
            values.put(name, axes, full(array, axes))
        for name, array in self.numbers(scenarios).items():
            spec = self.specs[name]
            if spec["scope"] == "one":
                shaped, axes = array[:, 0], "s"
            elif spec["scope"] == "category":
                shaped, axes = array, "sm"
            elif spec["scope"] == "node":
                shaped, axes = array, "si"
            elif spec["scope"] == "hub":
                shaped, axes = array[:, safe], "soj"
            else:
                ids = self.items(spec)
                place = np.array([ids.index(t["id"]) if t["id"] in ids else 0 for t in self.trucks])
                shaped, axes = array[:, place[networks[spec["job"]]]], "so"
            values.put(name, axes, full(shaped, axes))
        return values
