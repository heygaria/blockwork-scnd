def run(xp, serve_km, trips_now, is_customer, rate_out_now, payload_out, rate_in_now, payload_in):
    per_km = xp.where(is_customer > 0, rate_out_now * payload_out, rate_in_now * payload_in)
    return {"lane_cost": trips_now * 2 * serve_km * per_km}
