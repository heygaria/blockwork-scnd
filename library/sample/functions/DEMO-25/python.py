def run(xp, price, customer_km, qualifies, same_as_today, lowest_price, budget_share, budget, sales):
    line = 1.0 * lowest_price
    if budget is not None:
        line = xp.maximum(line, budget)
    elif sales is not None:
        line = xp.maximum(line, sales * budget_share)
    allowed = (same_as_today > 0) | ((qualifies > 0) & (price <= line))
    return {"objective": customer_km, "hard_ok": xp.where(allowed, 1.0, 0.0), "budget_line": line}
