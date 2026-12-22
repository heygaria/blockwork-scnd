def run(xp, stock_peak, tonnes_per_m2, dock_share, office_m2, is_open):
    storage = xp.sum(stock_peak / tonnes_per_m2, axis=4, keepdims=True)
    return {"area_site": (storage * (1 + dock_share) + office_m2) * is_open}
