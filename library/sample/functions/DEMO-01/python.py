import math


def run(xp, site_lat, site_lon, node_lat, node_lon):
    k = math.pi / 180.0
    a = xp.sin((node_lat - site_lat) * k / 2) ** 2
    b = xp.cos(site_lat * k) * xp.cos(node_lat * k) * xp.sin((node_lon - site_lon) * k / 2) ** 2
    return {"d_line": 2 * 6371.0 * xp.arcsin(xp.sqrt(xp.minimum(a + b, 1.0)))}
