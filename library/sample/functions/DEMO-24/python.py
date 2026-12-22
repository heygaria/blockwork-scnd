def run(xp, freight_out, asis_freight_out, new_share, least_saving):
    saving = xp.where(asis_freight_out > 0, (asis_freight_out - freight_out) / xp.where(asis_freight_out > 0, asis_freight_out, 1.0), 0.0)
    return {"qualifies": xp.where((new_share > 0) & (saving >= least_saving), 1.0, 0.0), "test_value": saving, "test_need": least_saving}
