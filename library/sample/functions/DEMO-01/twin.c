/* DEMO-01: straight-line distance over the globe, in km, from every hub to every place.
 * Twin written from the spec, without the Python. */
#include <math.h>

#define R_EARTH_KM 6371.0
#define RAD_PER_DEG (3.14159265358979323846 / 180.0)

void run(const double *const *in, double *const *out, const int *dims)
{
    const double *site_lat = in[0], *site_lon = in[1];
    const double *node_lat = in[2], *node_lon = in[3];
    double *d_line = out[0];
    int nj = dims[0], ni = dims[1];

    for (int j = 0; j < nj; j++) {
        double p1 = site_lat[j] * RAD_PER_DEG;
        for (int i = 0; i < ni; i++) {
            double p2 = node_lat[i] * RAD_PER_DEG;
            double sp = sin((p2 - p1) / 2.0);
            double sl = sin((node_lon[i] - site_lon[j]) * RAD_PER_DEG / 2.0);
            double a = sp * sp + cos(p1) * cos(p2) * sl * sl;
            if (a > 1.0) a = 1.0;
            d_line[j * ni + i] = 2.0 * R_EARTH_KM * asin(sqrt(a));
        }
    }
}
