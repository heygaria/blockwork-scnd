def run(xp, new_share, least_new_share):
    return {"qualifies": xp.where((new_share > 0) & (new_share >= least_new_share), 1.0, 0.0), "test_value": new_share, "test_need": least_new_share}
