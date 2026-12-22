def run(xp, site_volume, entry_charge, entry_load):
    trucks = xp.sum(site_volume, axis=4, keepdims=True) / xp.where(entry_load > 0, entry_load, 1.0) * xp.where(entry_load > 0, 1.0, 0.0)
    return {"cost_entry": xp.sum(entry_charge * trucks, axis=2, keepdims=True)}
