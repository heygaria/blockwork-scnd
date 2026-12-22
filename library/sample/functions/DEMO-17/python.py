def run(xp, price, coverage, budget):
    return {"objective": -coverage, "hard_ok": xp.where(price <= budget, 1.0, 0.0)}
