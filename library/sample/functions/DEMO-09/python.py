def run(xp, stock_peak, tonnes_per_m2, is_open):
    return {"area_site": xp.sum(stock_peak / tonnes_per_m2, axis=4, keepdims=True) * is_open}
