def run(xp, serve_km, volume_now, is_customer, fleet_out_start, fleet_out_km, fleet_out_min, fleet_out_load,
        fleet_in_start, fleet_in_km, fleet_in_min, fleet_in_load, truck_fill, freight_deal, world_freight):
    month = xp.sum(volume_now, axis=4, keepdims=True) / 12.0

    def cheapest(start, per_km, least, load):
        sizes = range(load.shape[5])
        trip = [xp.maximum(least[..., v], start[..., v] + per_km[..., v] * serve_km) for v in sizes]
        cap = [load[..., v] * truck_fill for v in sizes]
        bill = trips = None
        for a in sizes:
            full = xp.floor(month / cap[a] + 1e-9)
            rest = month - full * cap[a]
            last = trip[a]
            for b in sizes:
                last = xp.where(cap[b] + 1e-6 >= rest, xp.minimum(last, trip[b]), last)
            more = rest > 1e-6
            this, count = full * trip[a] + xp.where(more, last, 0.0), full + xp.where(more, 1.0, 0.0)
            if bill is None:
                bill, trips = this, count
            else:
                better = this < bill
                bill, trips = xp.where(better, this, bill), xp.where(better, count, trips)
        return bill, trips

    out, out_trips = cheapest(fleet_out_start, fleet_out_km, fleet_out_min, fleet_out_load)
    inn, in_trips = cheapest(fleet_in_start, fleet_in_km, fleet_in_min, fleet_in_load)
    customer = is_customer > 0
    return {"lane_cost": xp.where(customer, out, inn) * 12.0 * freight_deal * world_freight, "lane_trips": xp.where(customer, out_trips, in_trips) * 12.0}
