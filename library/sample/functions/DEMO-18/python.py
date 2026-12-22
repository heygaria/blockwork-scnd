def run(xp, counts, by_count_objective, by_count_hard_ok, by_count_price, by_count_price_doubt):
    ok = by_count_hard_ok > 0
    scored = xp.where(ok, by_count_objective, xp.inf)
    pick = xp.argmin(scored, axis=1)[:, None]
    some = xp.any(ok, axis=1, keepdims=True)
    here = xp.take_along_axis(by_count_price, pick, axis=1)
    doubt = xp.take_along_axis(by_count_price_doubt, pick, axis=1)
    close = xp.abs(by_count_price - here) <= xp.sqrt(by_count_price_doubt**2 + doubt**2)
    n_star = xp.where(some, xp.take_along_axis(xp.broadcast_to(counts, ok.shape), pick, axis=1), 0.0)
    return {"n_star": n_star, "tie": xp.where(ok & close, 1.0, 0.0)}
