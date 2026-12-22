def run(xp, serve_km, trips_now, tonnes_per_trip, is_customer, rate_out_now, min_out_now, rate_in_now, min_in_now):
    out = xp.maximum(rate_out_now * tonnes_per_trip * serve_km, min_out_now)
    inbound = xp.maximum(rate_in_now * tonnes_per_trip * serve_km, min_in_now)
    return {"lane_cost": trips_now * xp.where(is_customer > 0, out, inbound)}
