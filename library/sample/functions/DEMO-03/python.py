import math


def run(xp, site_lat, site_lon, node_lat, node_lon):
    north = xp.abs(node_lat - site_lat) * 111.2
    east = xp.abs(node_lon - site_lon) * 111.2 * xp.cos((node_lat + site_lat) / 2 * (math.pi / 180.0))
    return {"d_road_plain": north + east}
