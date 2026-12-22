def run(xp, cost_freight, cost_rent, cost_handling, cost_fixed, margin, cost_doubt, cost_entry):
    price = (cost_freight + cost_rent + cost_handling + cost_fixed) * (1 + margin)
    if cost_entry is not None:
        price = price + cost_entry
    return {"price": price, "price_doubt": price * cost_doubt}
