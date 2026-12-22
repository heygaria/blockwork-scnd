def run(xp, d_road, is_open):
    far = xp.where(is_open > 0, d_road, 1e12)
    first = xp.argmin(far, axis=2, keepdims=True)
    slots = xp.arange(is_open.shape[2]).reshape(1, 1, -1, 1, 1)
    return {"serves": xp.where(slots == first, 1.0, 0.0), "serve_km": xp.take_along_axis(d_road, first, axis=2)}
