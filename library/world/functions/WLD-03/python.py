def run(xp, rate_out, min_out, rate_in, min_in, world_freight):
    return {
        "rate_out_now": rate_out * world_freight, "min_out_now": min_out * world_freight,
        "rate_in_now": rate_in * world_freight, "min_in_now": min_in * world_freight,
    }
