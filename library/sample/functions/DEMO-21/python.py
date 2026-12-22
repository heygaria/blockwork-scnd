def run(xp, serve_km, volume_now, is_customer, lane_cost, site_volume, is_today):
    tonnes = xp.sum(volume_now, axis=4, keepdims=True) * is_customer
    total = xp.sum(tonnes, axis=3, keepdims=True)
    through = xp.sum(site_volume, axis=4, keepdims=True)
    whole = xp.sum(through, axis=2, keepdims=True)
    return {
        "customer_km": xp.sum(tonnes * serve_km, axis=3, keepdims=True) / xp.where(total > 0, total, 1.0),
        "freight_out": xp.sum(lane_cost * is_customer, axis=3, keepdims=True),
        "new_share": xp.sum(through * (1.0 - is_today), axis=2, keepdims=True) / xp.where(whole > 0, whole, 1.0),
    }
