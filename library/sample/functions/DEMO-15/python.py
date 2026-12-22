def run(xp, serve_km, orders, is_customer, speed_now, stop_hours, promise_hours):
    reach_km = xp.maximum(promise_hours - stop_hours, 0.0) * speed_now
    asked = orders * is_customer
    kept = xp.sum(xp.where(serve_km <= reach_km, asked, 0.0), axis=3, keepdims=True)
    return {"reach_km": reach_km, "coverage": kept / xp.sum(asked, axis=3, keepdims=True)}
