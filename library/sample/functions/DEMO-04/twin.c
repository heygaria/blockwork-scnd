/* DEMO-04: gives each place to its nearest open hub and states the distance. The first hub wins an exact tie.
 * Twin written from the spec, without the Python. */
#include <math.h>

void run(const double *const *in, double *const *out, const int *dims)
{
    const double *d_road = in[0], *is_open = in[1];
    double *serves = out[0], *serve_km = out[1];
    int nj = dims[0], ni = dims[1];

    for (int i = 0; i < ni; i++) {
        int best = -1;
        for (int j = 0; j < nj; j++) {
            if (is_open[j] == 0.0) continue;
            if (best < 0 || d_road[j * ni + i] < d_road[best * ni + i]) best = j;
        }
        serve_km[i] = best < 0 ? INFINITY : d_road[best * ni + i];
        if (best >= 0) serves[best * ni + i] = 1.0;
    }
}
