def run(xp, customer_km, price, coverage, promise_share, budget):
    ok = xp.where(price > -1.0, 1.0, 0.0)
    if coverage is not None and promise_share is not None:
        ok = ok * xp.where(coverage >= promise_share, 1.0, 0.0)
    if budget is not None:
        ok = ok * xp.where(price <= budget, 1.0, 0.0)
    return {"objective": customer_km, "hard_ok": ok}
