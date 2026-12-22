"""When there are too many networks to run, a solver (HiGHS) finds the strong ones in many different worlds.

The solver sees a straight-line version of the engine's own costs. It only decides which networks are worth a full
run; every figure anyone reads comes from the engine itself.
"""

import numpy as np

WORLDS = 21  # sampled worlds, on top of the expected one


def lines(job, scenario: dict, out: int, inn: int) -> dict:
    """Cost of serving each place from each hub, and the cost of opening it, read from one-hub networks."""
    hubs = len(job.model.hubs)
    networks = {"site": np.arange(hubs, dtype=np.int32)[:, None], "out": np.full(hubs, out), "in": np.full(hubs, inn), "n": np.ones(hubs, int)}
    values = job._wide(networks, scenario, {})
    places = len(job.model.nodes)
    lane = np.broadcast_to(values.get("lane_cost")[1], (1, hubs, 1, places, 1))[0, :, 0, :, 0]
    one = {n: np.broadcast_to(values.get(n)[1], (1, hubs, 1, 1, 1))[0, :, 0, 0, 0] for n in ("price", "cost_fixed")}
    share = job.model.fixed()["volume"].sum(1) * job.model.fixed()["is_customer"]
    share = share / share.sum()
    running = np.maximum(one["price"] - lane.sum(1) - one["cost_fixed"], 0.0)
    reach = None
    if "reach_km" in values and "serve_km" in values:
        shape = (1, hubs, 1, places, 1)
        reach = (np.broadcast_to(values.get("serve_km")[1], shape) <= np.broadcast_to(values.get("reach_km")[1], shape))[0, :, 0, :, 0]
    return {"serve": lane + running[:, None] * share, "open": one["cost_fixed"], "reach": reach}


def solve(job, cost: dict, count: int, need_reach: float | None) -> list | None:
    """The cheapest set of `count` hubs, or None when none meets the promise."""
    import highspy

    model = job.model
    hubs, places = cost["serve"].shape
    h = highspy.Highs()
    for name, value in (("output_flag", False), ("threads", 1), ("random_seed", 1), ("time_limit", 20.0), ("mip_rel_gap", 1e-4)):
        h.setOptionValue(name, value)
    scale = max(float(cost["serve"].max()), 1.0)
    use = [h.addBinary(obj=float(cost["open"][j]) / scale) for j in range(hubs)]
    serve = [[h.addVariable(lb=0.0, ub=1.0, obj=float(cost["serve"][j, i]) / scale) for i in range(places)] for j in range(hubs)]
    for i in range(places):
        h.addConstr(h.qsum(serve[j][i] for j in range(hubs)) == 1)
        for j in range(hubs):
            h.addConstr(serve[j][i] <= use[j])
    h.addConstr(h.qsum(use) == count)
    keep = set(model.case.get("must_keep", []))
    belts: dict = {}
    for j, hub in enumerate(model.hubs):
        belts.setdefault(hub.get("belt", hub["id"]), []).append(j)
        if hub["id"] in keep:
            h.addConstr(use[j] == 1)
    for group in belts.values():
        if len(group) > 1:
            h.addConstr(h.qsum(use[j] for j in group) <= 1)
    if need_reach is not None and cost["reach"] is not None:
        fixed = model.fixed()
        weight = np.where(fixed["orders"].sum() > 0, fixed["orders"], fixed["trips"]) * fixed["is_customer"]
        weight = weight / weight.sum()
        h.addConstr(h.qsum(float(weight[i]) * serve[j][i] for j in range(hubs) for i in range(places)
                           if weight[i] > 0 and cost["reach"][j, i] > 0) >= need_reach)
    h.run()
    if h.getModelStatus() not in (highspy.HighsModelStatus.kOptimal, highspy.HighsModelStatus.kTimeLimit):
        return None
    chosen = [j for j in range(hubs) if h.val(use[j]) > 0.5]
    return chosen if len(chosen) == count else None


def pool(job, most: int, seed: int = 7, worlds: int = WORLDS) -> dict:
    """Strong networks from the expected world and `worlds` sampled ones, plus every network one swap away."""
    model = job.model
    low, high = max(model.case["counts"].get("min", 1), len(model.case.get("must_keep", []))), model.case["counts"]["max"]
    promise = (model.case.get("promise") or {}).get("share")
    scenarios = [model.expected()]
    if worlds:
        drawn = model.sample(worlds, seed)
        scenarios += [{k: (None if v is None else v[w:w + 1]) for k, v in drawn.items()} for w in range(worlds)]
    outs, inns = model.truck_choices()
    found: dict = {}
    for scenario in scenarios:
        cost = lines(job, scenario, outs[0], inns[0])
        for count in range(low, high + 1):
            for need in {None, promise}:
                sites = solve(job, cost, count, need)
                if sites:
                    found[tuple(sites)] = found.get(tuple(sites), 0) + 1
    ranked = sorted(found, key=lambda s: (-found[s], s))
    sets = dict.fromkeys(ranked)
    if model.today:  # today's network is always worth a run: the goals compare with it
        ids = [h["id"] for h in model.hubs]
        sets.setdefault(tuple(sorted(ids.index(h) for h in model.today)))
    belts = [h.get("belt", h["id"]) for h in model.hubs]
    keep = {k for k, h in enumerate(model.hubs) if h["id"] in set(model.case.get("must_keep", []))}
    room = most // (len(outs) * len(inns))
    for sites in ranked:  # and every network one swap away from a strong one
        for leave in sites:
            if leave in keep:
                continue
            for enter in range(len(model.hubs)):
                new = tuple(sorted({*sites} - {leave} | {enter}))
                if len(new) == len(sites) and len({belts[k] for k in new}) == len(new) and len(sets) < room:
                    sets.setdefault(new)
    return model.pack_networks([(s, a, b) for s in sets for a in outs for b in inns])
