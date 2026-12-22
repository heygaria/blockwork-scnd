def run(xp, d_road_plain, known_km, world_detour):
    road = d_road_plain if known_km is None else xp.where(known_km > 0, known_km, d_road_plain)
    return {"d_road": road * world_detour}
