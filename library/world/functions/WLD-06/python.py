def run(xp, trips, volume, world_demand):
    return {"trips_now": trips * world_demand, "volume_now": volume * world_demand}
