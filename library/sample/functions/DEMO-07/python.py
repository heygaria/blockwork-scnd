def run(xp, site_volume, cycle_days, cover_days, n_sites):
    return {"stock": site_volume / 365.0 * (cycle_days + cover_days * xp.sqrt(n_sites))}
