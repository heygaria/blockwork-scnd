def run(xp, cost_freight, cost_rent, cost_handling, cost_fixed, margin, cost_doubt):
    price = (cost_freight + cost_rent + cost_handling + cost_fixed) * (1 + margin)
    return {"price": price, "price_doubt": price * cost_doubt}
