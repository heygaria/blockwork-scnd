def run(xp, site_volume, cycle_days, cover_days):
    return {"stock": site_volume / 365.0 * (cycle_days + cover_days)}
