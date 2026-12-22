def run(xp, lane_cost, area_site, rent_now, site_volume, handling_per_tonne, site_fixed, n_sites):
    return {
        "cost_freight": xp.sum(lane_cost, axis=3, keepdims=True),
        "cost_rent": xp.sum(area_site * rent_now, axis=2, keepdims=True) * 12.0,
        "cost_handling": xp.sum(site_volume, axis=(2, 4), keepdims=True) * handling_per_tonne,
        "cost_fixed": n_sites * site_fixed,
    }
