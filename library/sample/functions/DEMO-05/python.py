def run(xp, serves, volume_now, is_customer):
    return {"site_volume": xp.sum(serves * volume_now * is_customer, axis=3, keepdims=True)}
