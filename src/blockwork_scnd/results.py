"""Turn a finished run into the answer: which network, how sure, what it costs, and what would change it."""

import numpy as np

from blockwork_scnd import blocks
from blockwork_scnd.contract import SPOT, rule_holds
from blockwork_scnd.model import EVENT_LEVELS, GOALS
from blockwork_scnd.runtime import Values

SHOWN = 12  # networks listed in the ranking
SPREAD = 20_000  # scenarios behind each price range


def quantiles(values: np.ndarray, weight: np.ndarray, at=(0.1, 0.5, 0.9)) -> list:
    order = np.argsort(values, kind="stable")
    share = np.cumsum(weight[order]) / weight.sum()
    return [float(values[order][min(np.searchsorted(share, q), len(values) - 1)]) for q in at]


def one_network(job, networks: dict, k: int) -> dict:
    return {name: array[k:k + 1] for name, array in networks.items()}


def describe(job, networks: dict, k: int) -> dict:
    hubs = [job.model.hubs[h] for h in networks["site"][k] if h >= 0]
    mixed = {side: f"{sum(t['job'] == side for t in job.model.trucks)} sizes mixed" for side in ("out", "in")} if job.model.mixed else {}
    return {"hubs": [h["id"] for h in hubs], "names": [hub_name(h) for h in hubs], "count": len(hubs),
            "truck_out": mixed.get("out") or job.model.trucks[networks["out"][k]]["name"], "truck_in": mixed.get("in") or job.model.trucks[networks["in"][k]]["name"]}


def hub_name(hub: dict) -> str:
    belt, sub = hub.get("belt", ""), hub.get("sub_belt") or hub.get("name", "")
    return f"{belt}, {sub}" if belt and sub and sub != belt else belt or sub or hub["id"]


def detail(job, networks: dict, k: int, scenario: dict) -> dict:
    """Everything about one network in one scenario: sites, who serves whom, and each cost."""
    one = one_network(job, networks, k)
    r = job.evaluate(one, scenario, {}, beside=job.beside(networks, scenario))
    values, sites = r["values"], int(one["n"][0])

    def number(name):
        return float(job.table(values, name, (1, 1))[0, 0]) if name in values else None

    def by_site(name):
        if name not in values:
            return None
        array = np.asarray(values.get(name)[1])
        array = array.sum(axis=4) if array.shape[4] > 1 else array[..., 0]
        return [float(x) for x in np.broadcast_to(array[0, 0, :, 0], (one["site"].shape[1],))[:sites]]

    serves = np.broadcast_to(np.asarray(values.get("serves")[1])[0, 0, :, :, 0], (one["site"].shape[1], len(job.model.nodes)))
    parts = {p: number(f"cost_{p}") for p in ("freight", "rent", "handling", "fixed")} | ({"entry": number("cost_entry")} if "cost_entry" in values else {})
    distance = np.broadcast_to(np.asarray(values.get("serve_km")[1])[0, 0, 0, :, 0], (len(job.model.nodes),)) if "serve_km" in values else None
    out = {"price": number("price"), "coverage": number("coverage"), "parts": parts, "ok": bool(r["ok"][0, 0]), "setup": number("setup"), "carrying": number("carrying"),
           "km": number("customer_km"), "place_km": None if distance is None else [float(x) for x in distance],
           "served_by": [int(x) for x in serves.argmax(0)], "volume": by_site("site_volume"),
           "area": {side: by_site(name) for side, name in (("low", "area_low"), ("mid", "area_site"), ("high", "area_high"))}}
    if "price_doubt" in values:
        out["doubt"] = number("price_doubt")
    return out


def shown(job, networks: dict, k: int, scenario: dict) -> dict:
    """One network as the map and the town table draw it, at expected numbers."""
    seen, hubs = detail(job, networks, k, scenario), [job.model.hubs[h] for h in networks["site"][k] if h >= 0]
    return describe(job, networks, k) | {"sites": [{"id": h["id"], "name": hub_name(h), "lat": h["lat"], "lon": h["lon"], "today": h["id"] in job.model.today} for h in hubs],
                                         "served_by": seen["served_by"], "km": [None if x is None else round(x, 1) for x in seen["place_km"] or []]}


def report_stage(job, networks: dict, scenario: dict) -> dict:
    """The functions that explain rather than compute, on the expected scenario."""
    cards = job.runtime.stage("report")
    if not cards:
        return {}
    r = job.evaluate(networks, scenario, {})
    values = Values(job.runtime.aliases)
    for name, (axes, array) in r["answers"].held.items():
        array = np.asarray(array)
        values.put(name, axes.replace("s", ""), array[0] if "n" in axes else np.float64(array.ravel()[0]))
    best = r["best"][0]
    if "serve_km" in r["values"]:
        array = np.broadcast_to(np.asarray(r["values"].get("serve_km")[1]), (1, len(networks["n"]), 1, len(job.model.nodes), 1))
        values.put("best_serve_km", "ni", array[0, best, 0, :, 0])
    for name, array in job.model.fixed().items():
        values.put(name, "i" if array.shape == (len(job.model.nodes),) else "im" if array.ndim == 2 else "m" if array.ndim else "", array)
    for name, array in job.model.numbers(scenario).items():
        spec = job.model.specs[name]
        if spec["scope"] == "one":
            values.put(name, "", np.float64(array[0, 0]))
    before = set(values.held)
    job.runtime.plain("report", values, job.core_jobs)
    return {name: np.asarray(values.held[name][1], float).tolist() for name in values.held if name not in before}


def in_words(value: float, how: str | None) -> str:
    """A size, without its sign: the sentence around it says whether that is a rise or a saving."""
    value = abs(value)
    if how == "money":
        return f"₹{value / 1e7:.2f} Cr" if value >= 1e7 else f"₹{value / 1e5:.1f} lakh" if value >= 1e5 else f"₹{value:,.0f}"
    if how == "percent":
        return f"{value * 100:.1f}%"
    return f"{value:.0f}" if how == "whole" or float(value).is_integer() else f"{value:.2f}"


def said(job, networks: dict, scenario: dict) -> list[dict]:
    """What the engine's own functions have to say at expected numbers, in the sentences their cards carry."""
    r = job.evaluate(networks, scenario, {})
    spot = int(np.flatnonzero(r["counts"] == r["star"][0])[0]) if r["star"][0] in r["counts"] else 0
    out = []
    for card in job.runtime.cards:
        if not card.says:
            continue
        facts = {}
        for port in (*card.needs, *card.gives):
            if port.name in r["answers"]:
                row = np.asarray(r["answers"].get(port.name)[1], float)
                row = row.reshape(-1, row.shape[-1])[0] if row.ndim else row.reshape(1)
                facts[port.name] = float(row[spot] if len(row) > 1 else row[0])
            elif port.name in job.scalars:
                facts[port.name] = float(job.scalars[port.name])
        for rule, sentence in card.says:
            words = SPOT.findall(sentence)
            if all(n in facts for n, _ in words) and rule_holds(rule, facts, card.id):
                out.append({"function": card.name, "sentence": SPOT.sub(lambda m, facts=facts: in_words(facts[m[1]], m[2]), sentence)})
                break
    return out


def build(job, networks: dict, plan: dict, gathered: dict, *, engine: dict, notes: list, checked: dict) -> dict:
    """The whole result, ready for the viewer, the workbook and the file."""
    model, totals, columns = job.model, gathered["totals"], gathered["columns"]
    endings = {e["id"]: e.get("endings", {}) for e in model.events}
    chosen = {label: {k: v.get(label) for k, v in endings.items()} for label in ("best", "expected", "worst")}
    ends = job.endings(plan["screen"], chosen)
    middle = job.evaluate(networks, ends["expected"], {})
    passes = middle["ok"][0]
    status = "answer" if passes.any() else "no network meets every limit"
    # The answer: the best average over every scenario, among the networks that pass when things go as expected.
    average = totals["objective"] / columns["weight"].sum()
    price = totals["price"] / columns["weight"].sum()
    score = np.where(passes, average, np.inf) if passes.any() else average + 1e6 * np.abs(average).max() * (1 - totals["passes"] / columns["weight"].sum())
    ranked = np.lexsort((np.arange(len(score)), price, np.round(score / (np.abs(score[np.isfinite(score)]).max() or 1), 12)))
    pick = int(ranked[0])
    top = [int(k) for k in ranked[:SHOWN]]
    few = {name: array[top] for name, array in networks.items()}
    if plan["mode"] == "every" and plan["scenarios"] <= SPREAD:
        worlds = job.grid(plan["factors"], plan["events"])
    else:
        worlds = job.sample(SPREAD, plan["seed"] + 1)
    prices = np.empty((len(worlds["weight"]), len(top)))
    covers = np.full(prices.shape, np.nan)
    wanted = ("price", "coverage") if "coverage" in job.gives else ("price",)
    for part, r in job.run_many(few, worlds, wanted=wanted):  # prices alone: no network is judged here
        shape = (len(part), len(top))
        prices[part] = job.table(r["values"], "price", shape)
        if "coverage" in wanted:
            covers[part] = job.table(r["values"], "coverage", shape)
    whole = columns["weight"].sum()
    listing = []
    for spot, k in enumerate(top):
        low, mid, high = quantiles(prices[:, spot], worlds["weight"])
        listing.append({**describe(job, networks, k), "average": float(price[k]), "low": low, "mid": mid, "high": high,
                        "coverage": None if np.isnan(covers).all() else float(np.average(covers[:, spot], weights=worlds["weight"])),
                        "passes": float(totals["passes"][k] / whole), "wins": float(totals["wins"][k] / whole), "meets_limits": bool(passes[k])})
    share = {}
    for n in np.unique(columns["star"]):
        share[str(int(n))] = float(columns["weight"][columns["star"] == n].sum() / whole)
    expected = detail(job, networks, pick, ends["expected"])
    hubs = [model.hubs[h] for h in networks["site"][pick] if h >= 0]
    table = []
    for label in ("best", "expected", "worst"):
        r = job.evaluate(networks, ends[label], {})
        winner = int(r["winner"][0])
        mine = detail(job, networks, pick, ends[label])
        table.append({"label": label, "price": mine["price"], "coverage": mine["coverage"], "meets_limits": mine["ok"],
                      "best_network": describe(job, networks, winner) if winner >= 0 else None,
                      "best_price": float(r["price"][0, winner]) if winner >= 0 else None, "same": winner == pick,
                      "disruptions": [{"name": e["name"], "level": EVENT_LEVELS[int(x)]} for e, x in zip(model.events, ends[label]["events"][0], strict=True)]})
    curve = []
    for spot, n in enumerate(middle["counts"]):
        d = detail(job, networks, int(middle["best"][0, spot]), ends["expected"])
        curve.append({"count": int(n), "price": d["price"], "coverage": d["coverage"], "parts": d["parts"], "meets_limits": d["ok"], "doubt": d.get("doubt")})
    names = {n: model.label(n) for n in model.open} | {e["id"]: e["name"] for e in model.events}
    drivers = [{"name": names[r["name"]], "kind": r["kind"], "low": min(e["price"] for e in r["ends"].values()), "high": max(e["price"] for e in r["ends"].values()),
                "swing": r["swing"], "flips": r["flips"],
                "private": any(model.specs[n].get("private") for n in model.names if model.factor(n) == r["name"])} for r in plan["screen"]["rows"]]
    case, near = model.case, ends["expected"]
    say = lambda k: describe(job, networks, k)  # noqa: E731
    today = model.today_row(networks)
    return {
        "format": 2, "look": job.lock.get("look", {}), "title": case["title"], "sample": bool(case.get("sample")), "goal": GOALS[case["goal"]],
        "limits": {"promise": case.get("promise"), "budget": case.get("budget"), "rules": case.get("rules", []), "counts": case["counts"],
                   "must_keep": case.get("must_keep", []), "today": (case.get("today") or {}).get("cost")},
        "engine": engine,
        "answer": {
            "status": status, **describe(job, networks, pick), "price": expected["price"], "average": listing[0]["average"], "low": listing[0]["low"],
            "mid": listing[0]["mid"], "high": listing[0]["high"], "doubt": expected.get("doubt"), "coverage": expected["coverage"], "parts": expected["parts"],
            "setup": expected["setup"], "carrying": expected["carrying"], "passes": listing[0]["passes"], "wins": listing[0]["wins"], "count_share": share,
            "sites": [{"id": h["id"], "name": hub_name(h), "region": h.get("region", ""), "lat": h["lat"], "lon": h["lon"],
                       "area": None if expected["area"]["mid"] is None else expected["area"]["mid"][k],
                       "area_low": None if expected["area"]["low"] is None else expected["area"]["low"][k],
                       "area_high": None if expected["area"]["high"] is None else expected["area"]["high"][k],
                       "tonnes": None if expected["volume"] is None else expected["volume"][k],
                       "customers": sum(s == k and n["kind"] == "customer" for s, n in zip(expected["served_by"], model.nodes, strict=True))} for k, h in enumerate(hubs)],
        },
        "places": [{"name": n["name"], "kind": n["kind"], "lat": n["lat"], "lon": n["lon"], "site": s, "tonnes": float(v)}
                   for n, s, v in zip(model.nodes, expected["served_by"], model.fixed()["volume"].sum(1), strict=True)],
        "now": blocks.state(job, blocks.one(job, networks, pick, near)["values"], len(hubs)) | {"stays": pick == today},
        "target": (case.get("sales") or {}).get("target"), "years": {"now": "Today", "then": "Planned year"} | case.get("years", {}),
        "periods": blocks.periods(job, networks, pick, near, say), "rules": blocks.rules(job, networks, pick, near, say), "rule_test": blocks.rule_test(job, networks, near, say),
        "calendar": blocks.calendar(job, networks, pick, near, [hub_name(h) for h in hubs]), "margin": blocks.margin(job, networks, pick, ends),
        "chain": blocks.chain(job, networks, pick, near), "switches": blocks.switches(job, networks, plan["screen"], totals, pick, lambda k: shown(job, networks, k, near)),
        "endings": table, "ranking": listing, "curve": curve, "drivers": drivers,
        "said": said(job, networks, ends["expected"]), "report": report_stage(job, networks, ends["expected"]),
        "run": {k: plan[k] for k in ("mode", "scenarios", "tests", "calculations", "functions", "networks", "everything", "seed")}
               | {"tested": [names[f] for f in plan["factors"]], "held": [names[f] for f in plan["held"]], "tested_disruptions": [model.events[k]["name"] for k in plan["events"]]},
        "checked": checked, "notes": notes, "disruptions": [{"name": e["name"], "story": e["story"], "source": e["source"], "grade": e["grade"],
                                                             "setting": e.get("setting", "test"), "likelihood": e["likelihood"]} for e in model.events],
    }
