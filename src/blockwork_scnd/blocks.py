"""What each block on the result page reads: every figure is worked out here, by the engine, before the page opens.

The page holds no formula. A switch on it looks up an answer that was run beforehand.
"""

import math

import numpy as np

from blockwork_scnd.contract import base_name
from blockwork_scnd.model import EVENT_LEVELS, GOALS
from blockwork_scnd.sheet import APART, gap, look_first

MOST_SETTINGS = 6_561  # eight switches of three levels
MOST_COMPARED = 400  # networks a switch setting may choose from, when a study has more
PARTS = ("freight", "rent", "handling", "fixed", "entry")
WORDS = {"off": "Off", "good": "Mild", "mid": "Middling", "worst": "Worst"}
SAID = {  # plain words for what the frame itself hands to functions
    "node_lat": "Place, latitude", "node_lon": "Place, longitude", "site_lat": "Warehouse, latitude", "site_lon": "Warehouse, longitude",
    "trips": "Trips a year to each place", "volume": "Tonnes a year for each place", "orders": "Orders a year from each place",
    "order_weight": "Weight of one order", "tonnes_per_trip": "Tonnes on each trip", "backhaul": "Trips that carry a load back",
    "unit_kg": "Weight of one unit", "unit_m3": "Size of one unit", "max_stack": "Layers a product can be stacked", "n_sites": "Warehouses open",
    "promise_hours": "Hours promised", "promise_share": "Share of orders promised", "budget": "Budget", "sales": "Sales", "today_cost": "Cost today",
    "today_distance": "Distance today", "world_detour": "Detours in this future", "world_delay_days": "Days of delay in this future",
    "world_freight": "Truck rates in this future", "world_wage": "Wages in this future", "world_rent": "Rent in this future",
    "world_speed": "Truck speed in this future", "world_demand": "Demand in this future",
}
UNSAID = {"is_open", "is_customer", "is_today", "same_as_today", "is_slow", "from_warehouse", "to_warehouse"}  # yes or no marks that only steer a function
BESIDE_WORDS = {"asis_": "if you stay as you are", "lowest_": "at the cheapest network that passes"}
SHELVES = {"number": "Cost levels", "event": "Volume, weather and shocks"}


def short(value: float) -> float | None:
    """Six figures are more than anyone reads, and they keep the file small."""
    value = float(value)
    return float(f"{value:.6g}") if math.isfinite(value) else None


def row_of(networks: dict, k: int) -> dict:
    return {name: array[k:k + 1] for name, array in networks.items()}


def one(job, networks: dict, k: int, scenario: dict, beside: dict | None = None) -> dict:
    return job.evaluate(row_of(networks, k), scenario, {}, beside=beside or job.beside(networks, scenario))


def figure(job, values, name: str) -> float | None:
    return float(job.table(values, name, (1, 1))[0, 0]) if name in values else None


def tonnes(job, values) -> float:
    return job.model.tonnes() * figure(job, values, "world_demand")


def state(job, values, sites: int) -> dict:
    """One network in one year, in the figures the cards and charts share."""
    parts = {p: figure(job, values, f"cost_{p}") for p in PARTS}
    moved, price, sales = tonnes(job, values), figure(job, values, "price"), figure(job, values, "sales")
    out = figure(job, values, "freight_out")
    space = np.broadcast_to(np.asarray(values.get("area_site")[1])[0, 0, :, 0, 0], (max(sites, values.get("is_open")[1].shape[2]),))[:sites]
    return {"price": price, "parts": {k: v for k, v in parts.items() if v is not None}, "cost": sum(v for v in parts.values() if v is not None),
            "freight_out": out, "freight_in": None if out is None or parts["freight"] is None else parts["freight"] - out, "tonnes": moved, "sales": sales,
            "share": price / sales if sales else None, "per_tonne": price / moved if moved else None, "freight_out_per_tonne": out / moved if out is not None and moved else None,
            "km": figure(job, values, "customer_km"), "coverage": figure(job, values, "coverage"), "area": float(space.sum())}


# --- Today, the planned year as you are, and the planned year with the answer -----------------------------------------------


def as_of_today(case: dict) -> dict:
    """The same brief with today's volumes and today's rates in place of the planned year's."""
    today, nodes = case.get("today") or {}, []
    for node in case["nodes"]:
        held = node.get("volume_today")
        if held is None:
            nodes.append(node)
            continue
        before, now = sum(node["volume"].values()), sum(held.values())
        nodes.append(node | {"volume": held, "trips": node.get("trips_today") or max(node["trips"] * now / before, 1e-9) if before else node["trips"]})
    sales = case.get("sales")
    if sales and today.get("per_tonne"):
        sales = {"per_tonne": today["per_tonne"]}
    return case | {"nodes": nodes, "rates_then": today.get("rates", {})} | ({"sales": sales} if sales else {})


def periods(job, networks: dict, pick: int, scenario: dict, describe) -> list | None:
    row = job.model.today_row(networks)
    if row is None:
        return None
    case, (_, rows, events) = job.model.case, job.source
    words = {"now": "Today", "then": "Planned year"} | case.get("years", {})
    out = []

    def add(name, label, where, k, **more):
        r = one(where, networks, k, scenario)
        out.append({"id": name, "label": label, "names": describe(k)["names"], **state(where, r["values"], int(networks["n"][k])), **more})

    then = type(job)(job.folder, as_of_today(case), rows, events)
    add("today", words["now"], then, row)
    add("as-is", f"{words['then']}, as you are", job, row)
    if pick != row:
        add("answer", f"{words['then']}, with the answer", job, pick, passes=True)
    else:  # staying won: show the change that came closest
        r = job.evaluate(networks, scenario, {})
        shape = r["price"].shape
        score = -job.table(r["values"], "test_value", shape)[0] if "test_value" in r["values"] else r["objective"][0]
        score = np.where(job.table(r["values"], "same_as_today", shape)[0] > 0, np.inf, score)
        k = int(np.argmin(score))
        if np.isfinite(score[k]):
            add("closest", f"{words['then']}, closest change", job, k, passes=bool(r["ok"][0, k]))
    return out


# --- The rule in use, and what the others would choose ----------------------------------------------------------------------


def rules(job, networks: dict, pick: int, scenario: dict, describe) -> list:
    """The choice each goal would make at expected numbers. The first row is the goal this brief asked for."""
    case, (_, rows, events) = job.model.case, job.source
    out = []
    for goal in (case["goal"], *job.lock.get("rules", {})):
        judge = job if goal == case["goal"] else type(job)(job.folder, case, rows, events, rule=goal)
        k = pick if judge is job else int(judge.evaluate(networks, scenario, {})["winner"][0])
        if k < 0:
            out.append({"goal": goal, "words": GOALS[goal], "used": judge is job, "names": None})
            continue
        seen = state(job, one(job, networks, k, scenario)["values"], int(networks["n"][k]))
        out.append({"goal": goal, "words": GOALS[goal], "used": judge is job, "same": k == pick, "stays": k == job.model.today_row(networks),
                    **{n: describe(k)[n] for n in ("names", "count")}, **{n: seen[n] for n in ("price", "km", "coverage", "freight_out")}})
    return out


def rule_test(job, networks: dict, scenario: dict, describe) -> dict | None:
    """How close each network comes to passing the goal's own test, and what an easier test would let through."""
    port = next((p for c in job.runtime.stage("network") for p in c.gives if p.name == "test_value"), None)
    if port is None:
        return None
    r = job.evaluate(networks, scenario, {})
    shape, values = r["price"].shape, r["values"]
    value, need = job.table(values, "test_value", shape)[0], float(job.table(values, "test_need", (1, 1))[0, 0])
    price, km = r["price"][0], job.table(values, "customer_km", shape)[0] if "customer_km" in values else np.full(shape[1], np.nan)
    others = np.flatnonzero(job.table(values, "same_as_today", shape)[0] == 0)
    if not len(others):
        return None
    order = others[np.lexsort((others, price[others], -value[others]))]
    row = lambda k: {"names": describe(int(k))["names"], "value": float(value[k]), "price": float(price[k]), "km": float(km[k]), "passes": bool(value[k] >= need), "allowed": bool(r["ok"][0, k])}  # noqa: E731
    steps = []
    for part in (0.25, 0.5, 0.75, 1.0):
        through = others[value[others] >= need * part]
        steps.append({"need": need * part, "pass": len(through), "cheapest": describe(int(through[np.argmin(price[through])]))["names"] if len(through) else None})
    line = float(job.table(values, "budget_line", (1, 1))[0, 0]) if "budget_line" in values else None
    return {"measure": port.label or "What the test measures", "unit": port.unit, "need": need, "tested": len(others), "passing": int((value[others] >= need).sum()),
            "budget_line": line, "rows": [row(k) for k in order[:10]], "steps": steps}


# --- The year, month by month -----------------------------------------------------------------------------------------------


def calendar(job, networks: dict, k: int, scenario: dict, names: list) -> dict | None:
    model = job.model
    if not model.months:
        return None
    values, sites = one(job, networks, k, scenario)["values"], len(names)

    def monthly(name, axis=None):
        if name not in values:
            return None
        array = np.asarray(values.monthly[values.real(name)][1] if values.real(name) in values.monthly else values.get(name)[1])
        array = np.broadcast_to(array, (len(model.months), *array.shape[1:]))
        return array[:, 0, :, 0, :].sum(-1)[:, :sites] if axis == "j" else array[:, 0, 0, 0, 0]

    space = np.asarray(values.space if values.space is not None else values.monthly["area_site"][1])
    space = np.broadcast_to(space, (len(model.months), *space.shape[1:]))[:, 0, :, 0, 0]
    price, freight, demand, through = monthly("price"), monthly("cost_freight"), monthly("world_demand"), monthly("site_volume", "j")
    held = [(e, EVENT_LEVELS[int(scenario["events"][0, n])]) for n, e in enumerate(model.events) if e.get("applies", {}).get("months")]
    kinds = []
    for t, month in enumerate(model.months):
        kinds.append({"id": month["id"], "name": month["name"], "months": month["months"], "in": month.get("in"), "story": month.get("story", ""), "source": month.get("source", ""),
                      "effects": month.get("effects", {}), "volume": float(demand[t]), "price": float(price[t]) / 12, "freight": None if freight is None else float(freight[t]) / 12,
                      "space": [float(x) for x in np.resize(space[t], sites)], "tonnes": None if through is None else [float(x) / 12 for x in np.resize(through[t], sites)],
                      "shocks": [{"name": e["name"], "level": level} for e, level in held if month["id"] in e["applies"]["months"]]})
    return {"kinds": kinds, "sites": names, "space_paid": model.case.get("space_paid", "peak")}


# --- Money: cost, price and margin ------------------------------------------------------------------------------------------


def margin(job, networks: dict, k: int, ends: dict) -> dict | None:
    """What each part costs, what the client pays for it, and what is left. A part has its own price only when the engine gives one."""
    out = []
    for label in ("best", "expected", "worst"):
        values = one(job, networks, k, ends[label])["values"]
        lines = [{"part": p, "cost": figure(job, values, f"cost_{p}"), "price": figure(job, values, f"price_{p}")} for p in PARTS if f"cost_{p}" in values]
        price, cost = figure(job, values, "price"), sum(x["cost"] for x in lines)
        known = sum(x["price"] if x["price"] is not None else x["cost"] for x in lines)
        by_part = any(x["price"] is not None for x in lines) and abs(known - price) <= 1e-6 * abs(price)
        if by_part:  # a part without a price of its own passes on at cost
            lines = [x | {"price": x["cost"] if x["price"] is None else x["price"]} for x in lines]
        out.append({"label": label, "lines": lines, "cost": cost, "price": price, "margin": price - cost, "share": (price - cost) / price if price else None, "by_part": by_part})
    return {"ends": out} if out[1]["cost"] else None


# --- Each step, numbers in and numbers out ----------------------------------------------------------------------------------


def chain(job, networks: dict, k: int, scenario: dict) -> list:
    """Every step behind the price of the chosen network, with the values that went in and came out. No formula is shown."""
    values, sites = one(job, networks, k, scenario)["values"], int(networks["n"][k])
    behind = job.runtime.behind(("price",))
    labels = {p.name: p.label for c in job.runtime.stage("network") for p in (*c.needs, *c.gives) if p.label}
    words = SAID | job.lock.get("words", {})
    units = {p.name: p.unit for c in job.runtime.stage("network") for p in (*c.needs, *c.gives) if p.unit}

    def read(name):
        if name not in values or name in UNSAID:
            return None
        array = values.get(name)[1]
        array = np.asarray(array, float)[0, 0] if np.asarray(array).shape[0] else None
        spec = job.model.specs.get(name)
        plain = base_name(name)
        label = labels.get(name) or (spec["label"] if spec else words.get(plain) or plain.replace("_", " ").capitalize())
        label += next((f", {said}" for start, said in BESIDE_WORDS.items() if plain != name and name.startswith(start)), "")
        about = {"name": label, "unit": units.get(name) or (spec or {}).get("unit", "")}
        if array.size == 1:
            return about | {"value": short(array.ravel()[0])}
        if array.shape[0] > 1:
            array = array[:sites]
        if array.size == array.shape[0]:
            return about | {"sites": [short(x) for x in array.ravel()]}
        return about | {"from": short(array.min()), "to": short(array.max()), "how_many": int(array.size)}

    out = []
    for card in job.runtime.stage("network"):
        if card.id in behind:
            out.append({"id": card.id, "name": card.name, "does": card.does, "in": [x for x in (read(p.name) for p in card.needs) if x], "out": [x for x in (read(p.name) for p in card.gives) if x]})
    return out


# --- Switches: every setting, run beforehand --------------------------------------------------------------------------------


def _switch(job, entry: dict, ends: dict) -> dict:
    """What one switch says beside its buttons."""
    model = job.model
    about = {"id": entry["name"], "kind": entry["kind"], "swing": entry["swing"], "flips": entry["flips"], "private": False}
    if entry["kind"] == "event":
        event = model.events[entry["index"]]
        allowed = model.event_levels(entry["index"])
        words = event.get("levels", {})
        chance = [event["likelihood"][EVENT_LEVELS[x]] for x in allowed]
        return about | {"name": event["name"], "shelf": SHELVES["event"], "levels": [{"words": words.get(EVENT_LEVELS[x], WORDS[EVENT_LEVELS[x]])} for x in allowed],
                        "story": event["story"], "source": event["source"], "grade": event["grade"], "expected": int(np.argmax(chance)), "good": 0, "bad": len(allowed) - 1}
    names = [n for n in model.names if model.factor(n) == entry["name"]]
    spec, rows = model.specs[names[0]], [r for r in model.rows if r["variable"] in names and r["use"] == "Use" and r["yours"] is None and r["low"] < r["high"]]
    band = model.bands[names[0]]
    single = len(names) == 1 and not np.ptp(band, axis=1).any()  # one number, or the same number for every item
    low, high = entry["ends"]["0"], entry["ends"]["2"]
    good = 0 if (low["goal"], low["price"]) <= (high["goal"], high["price"]) else 2
    sources = list(dict.fromkeys(r["source"] for r in rows if r.get("source")))
    return about | {"name": model.label(entry["name"]), "shelf": spec.get("shelf", SHELVES["number"]), "private": bool(spec.get("private")),
                    "levels": [{"words": w, "value": short(band[x][0]) if single else None} for x, w in enumerate(("Low", "Expected", "High"))], "unit": spec["unit"] if single else "",
                    "story": "" if single else f"Moves {len(rows)} numbers together.", "source": "; ".join(sources[:2]) + (f" and {len(sources) - 2} more" if len(sources) > 2 else ""),
                    "grade": max((r.get("grade", "D") for r in rows), default="D"), "expected": 1, "good": good, "bad": 2 - good}


def _choose(job, screen: dict) -> list:
    """The inputs that move the answer most, while every combination of them still fits the file."""
    rows = [r for r in screen["rows"] if r["flips"] or max(r["swing"], r["goal_swing"]) > 1e-9]
    asked = job.model.case.get("switches")
    if asked:
        rows = sorted((r for r in rows if r["name"] in asked), key=lambda r: asked.index(r["name"]))
    else:
        rows.sort(key=lambda r: (not r["flips"], -max(r["swing"], min(r["goal_swing"], 1.0))))
    out, size = [], 1
    for row in rows:
        ways = 3 if row["kind"] == "number" else len(job.model.event_levels(row["index"]))
        if size * ways <= MOST_SETTINGS:
            out.append(row)
            size *= ways
    return out


def _few(networks: dict, totals: dict, pick: int, today: int | None) -> np.ndarray:
    """All networks, or the ones that won anywhere, the cheapest, the answer and today's."""
    size = len(networks["n"])
    if size <= MOST_COMPARED:
        return np.arange(size)
    wins, price = totals["wins"], totals["price"]
    first = [pick, *([] if today is None else [today]), *np.argsort(-wins, kind="stable")[:MOST_COMPARED // 2], *np.argsort(price, kind="stable")[:MOST_COMPARED // 2]]
    return np.unique(first)


def switches(job, networks: dict, screen: dict, totals: dict, pick: int, detail) -> dict | None:
    """Run every combination of the chosen switches and keep what the page shows for each."""
    model, rows = job.model, _choose(job, screen)
    if not rows:
        return None
    rows.sort(key=lambda r: r["kind"] == "event")  # the grid lists numbers before disruptions; the first changes slowest
    scenarios = model.grid([r["name"] for r in rows if r["kind"] == "number"], [r["index"] for r in rows if r["kind"] == "event"])
    today = model.today_row(networks)
    chosen = _few(networks, totals, pick, today)
    few = {name: array[chosen] for name, array in networks.items()}
    today = None if today is None else int(np.flatnonzero(chosen == today)[0])
    count = len(scenarios["weight"])
    wanted = [n for n in ("price", "coverage", "customer_km", "freight_out", "test_value", *[f"{kind}_{p}" for kind in ("cost", "price") for p in PARTS])]
    record: dict = {"network": np.empty(count, int), "meets": np.empty(count, int), "tonnes": np.empty(count)}
    for part, r in job.run_many(few, scenarios):
        values, shape, line = r["values"], r["price"].shape, np.arange(len(part))
        won = np.where(r["winner"] >= 0, r["winner"], np.where(r["ok"], r["objective"], r["objective"] + 1e30).argmin(1))
        record["network"][part], record["meets"][part] = won, r["winner"] >= 0
        record["tonnes"][part] = model.tonnes() * job.table(values, "world_demand", (shape[0], 1))[:, 0]
        space = np.broadcast_to(np.asarray(values.get("area_site")[1])[:, :, :, 0, 0], (*shape, few["site"].shape[1]))
        new = 1.0 - np.asarray(values.get("is_today")[1])[0, :, :, 0, 0]
        given = {n: job.table(values, n, shape) for n in wanted if n in values} | {"space": space.sum(2), "space_new": (space * new).sum(2)}
        if "sales" in values:
            record.setdefault("sales", np.empty(count))[part] = job.table(values, "sales", (shape[0], 1))[:, 0]
        for name, table in given.items():
            record.setdefault(name, np.empty(count))[part] = table[line, won]
            if today is not None and name not in ("test_value", "space_new"):
                record.setdefault(f"asis_{name}", np.empty(count))[part] = table[:, today]
    used = np.unique(record["network"])
    record["network"] = np.searchsorted(used, record["network"])
    shown = [_switch(job, r, screen) for r in rows]
    return {
        "switches": shown, "sizes": [len(s["levels"]) for s in shown], "settings": count,
        "held": sum(1 for r in screen["rows"] if r["swing"] > 0) - sum(1 for r in rows if r["swing"] > 0),
        "networks": [detail(int(chosen[k])) for k in used], "today": None if today is None else detail(int(chosen[today])),
        "record": {n: [int(x) for x in a] if n in ("network", "meets") else [short(x) for x in a] for n, a in record.items()},
    }


# --- Two sources for one number ------------------------------------------------------------------------------------------------



def market(rows: list, numbers: dict, say_for) -> dict | None:
    """Every number with a second source, the widest gaps first."""
    out = []
    for row in rows:
        apart = gap(row) if row["variable"] in numbers and row["use"] == "Use" else None
        if apart is None:
            continue
        out.append({"name": numbers[row["variable"]]["label"], "for": say_for(row), "unit": numbers[row["variable"]]["unit"], "low": row["low"], "high": row["high"], "source": row["source"],
                    "other_low": row["other"]["low"], "other_high": row["other"]["high"], "other_source": row["other"]["source"], "gap": apart, "flagged": look_first(row), "settled": row["yours"]})
    out.sort(key=lambda r: (not r["flagged"], r["settled"] is not None, -abs(r["gap"])))
    return {"limit": APART, "rows": out, "flagged": sum(r["flagged"] for r in out), "open": sum(r["flagged"] and r["settled"] is None for r in out)} if out else None
