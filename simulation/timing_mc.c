/* Monte Carlo simulation of the open-loop actuation timing of the sorting cell.
 *
 * Timing model (manuscript Eqs. 1-3):
 *   t_rel = t0 + (d_i - d_off) / v_hat                       scheduled release
 *   t_c   = t0 + (d_i - c) / v                               contact time at station i
 *   L     = t_c - t_rel - delta                              arrival lead
 *   deflection requires  tau_s <= L <= T_hold
 *
 * Experiments (one CSV each, written to the directory given as argv[1]):
 *   A  isolated workpiece: P(deflection) vs systematic belt-speed error, per station
 *   A2 isolated workpiece at S4: P(deflection) vs speed error for several T_hold
 *   B  isolated workpiece at S4: P(deflection) over (contact offset c, speed error)
 *   D  sensitivity of the headline results to the assumed distributions
 *   C  workpiece streams: P(correct sorting) vs mean feed interval for several T_hold,
 *      including trigger cooldown, hold restarts and interception by upstream blades
 *
 * Usage: timing_mc <outdir>
 */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>

static const double V_HAT = 0.0467;   /* m/s, host belt-speed constant      */
static const double D_OFF = 0.30;     /* m, trigger offset                   */
static const double D[4] = {0.50, 1.00, 1.50, 2.00}; /* m, station distances */
static double DELTA_MAX = 0.65; /* s, upper bound of dispatch delay    */
static double TAU_LO = 0.20, TAU_HI = 0.30; /* s, servo travel time    */
static double SIGMA_V = 0.01;   /* per-workpiece relative speed scatter */
static const double R_BALL = 0.035;
static double MIX[4] = {0.25, 0.25, 0.25, 0.25}; /* station probabilities */
static double C_OFF = 0.20;   /* m, workpiece radius                 */
static const double COOLDOWN = 2.0;   /* s, trigger cooldown                 */

/* xoshiro256** */
static uint64_t s[4];
static inline uint64_t rotl(uint64_t x, int k) { return (x << k) | (x >> (64 - k)); }
static inline uint64_t next(void) {
    uint64_t r = rotl(s[1] * 5, 7) * 9, t = s[1] << 17;
    s[2] ^= s[0]; s[3] ^= s[1]; s[1] ^= s[2]; s[0] ^= s[3]; s[2] ^= t; s[3] = rotl(s[3], 45);
    return r;
}
static inline double unif(void) { return (next() >> 11) * 0x1.0p-53; }
static inline double gauss(void) {
    double u = unif(), v = unif();
    if (u < 1e-300) u = 1e-300;
    return sqrt(-2.0 * log(u)) * cos(2.0 * M_PI * v);
}
static void seed(uint64_t x) {
    for (int i = 0; i < 4; i++) { x += 0x9E3779B97F4A7C15ULL; uint64_t z = x;
        z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ULL; z = (z ^ (z >> 27)) * 0x94D049BB133111EBULL;
        s[i] = z ^ (z >> 31); }
}

/* one isolated event: returns 1 if deflected */
static inline int isolated(int st, double c, double eps_bias, double t_hold) {
    double v = V_HAT * (1.0 + eps_bias + SIGMA_V * gauss());
    double delta = DELTA_MAX * unif();
    double tau = TAU_LO + (TAU_HI - TAU_LO) * unif();
    double L = (D[st] - c) / v - (D[st] - D_OFF) / V_HAT - delta;
    return L >= tau && L <= t_hold;
}

/* ---- stream simulation -------------------------------------------------- */
#define NMAX 400
typedef struct { double a, b; } iv;

static int merge(double *cmd, int n, double t_hold, iv *out) {
    /* commands sorted ascending; a repeated command restarts the hold */
    int m = 0;
    for (int i = 0; i < n; i++) {
        double a = cmd[i], b = cmd[i] + t_hold;
        if (m && a <= out[m - 1].b) { if (b > out[m - 1].b) out[m - 1].b = b; }
        else { out[m].a = a; out[m].b = b; m++; }
    }
    return m;
}
static int cmpd(const void *x, const void *y) {
    double a = *(const double *)x, b = *(const double *)y; return (a > b) - (a < b);
}

/* returns number of correctly sorted workpieces in one stream of n units */
static int stream(int n, double mean_iv, double t_hold, double c, int *missed) {
    static double t0[NMAX], v[NMAX], cmd[4][NMAX], tau[NMAX];
    static int st[NMAX], det[NMAX], nc[4];
    static iv blade[4][NMAX];
    static int nb[4];
    double t = 0.0, last = -1e9;
    memset(nc, 0, sizeof nc);
    for (int k = 0; k < n; k++) {
        if (k) { double g = mean_iv + (unif() * 2.0 - 1.0) * fmin(1.0, 0.5 * mean_iv); t += g; }
        t0[k] = t;
        { double u = unif(), acc = 0; st[k] = 3; for (int q = 0; q < 4; q++) { acc += MIX[q]; if (u < acc) { st[k] = q; break; } } }
        v[k] = V_HAT * (1.0 + SIGMA_V * gauss());
        tau[k] = TAU_LO + (TAU_HI - TAU_LO) * unif();
        det[k] = (t - last) >= COOLDOWN;
        if (det[k]) {
            last = t;
            double rel = t + (D[st[k]] - D_OFF) / V_HAT, delta = DELTA_MAX * unif();
            cmd[st[k]][nc[st[k]]++] = rel + delta;
        }
    }
    double tau_m = 0.5 * (TAU_LO + TAU_HI);
    for (int j = 0; j < 4; j++) { qsort(cmd[j], nc[j], sizeof(double), cmpd); nb[j] = merge(cmd[j], nc[j], t_hold, blade[j]); }
    int ok = 0; *missed = 0;
    for (int k = 0; k < n; k++) {
        if (!det[k]) { (*missed)++; continue; }
        int fail = 0;
        /* interception by an upstream blade: the workpiece span overlaps the blade's sweep */
        for (int j = 0; j < st[k] && !fail; j++) {
            double tc = t0[k] + (D[j] - c) / v[k], h = R_BALL / v[k];
            for (int b = 0; b < nb[j]; b++)
                if (tc + h >= blade[j][b].a && tc - h <= blade[j][b].b + tau_m) { fail = 1; break; }
        }
        if (!fail) {
            /* target: contact time must fall where the blade is fully deployed */
            int j = st[k], hit = 0;
            double tc = t0[k] + (D[j] - c) / v[k];
            for (int b = 0; b < nb[j]; b++)
                if (tc >= blade[j][b].a + tau[k] && tc <= blade[j][b].b) { hit = 1; break; }
            fail = !hit;
        }
        ok += !fail;
    }
    return ok;
}

int main(int argc, char **argv) {
    if (argc < 2) { fprintf(stderr, "usage: %s outdir\n", argv[0]); return 1; }
    char path[512]; FILE *f;
    seed(20261224);

    /* A: P(deflection) vs speed error, c = 0.20 m, T_hold = 5 s */
    snprintf(path, sizeof path, "%s/sim_A_speed_error.csv", argv[1]); f = fopen(path, "w");
    fprintf(f, "eps_pct,S1,S2,S3,S4\n");
    for (int e = -60; e <= 60; e++) {
        double eps = e * 0.0025; fprintf(f, "%.2f", eps * 100);
        for (int i = 0; i < 4; i++) { int h = 0, N = 200000; for (int r = 0; r < N; r++) h += isolated(i, 0.20, eps, 5.0); fprintf(f, ",%.5f", (double)h / N); }
        fprintf(f, "\n");
    }
    fclose(f);

    /* A2: S4, P(deflection) vs speed error for several T_hold, c = 0.20 m */
    snprintf(path, sizeof path, "%s/sim_A2_hold_S4.csv", argv[1]); f = fopen(path, "w");
    fprintf(f, "eps_pct,T3,T5,T8\n");
    { const double TH2[3] = {3.0, 5.0, 8.0};
      for (int e = -80; e <= 60; e++) { double eps = e * 0.0025; fprintf(f, "%.2f", eps * 100);
        for (int h = 0; h < 3; h++) { int x = 0, N = 200000; for (int r = 0; r < N; r++) x += isolated(3, 0.20, eps, TH2[h]); fprintf(f, ",%.5f", (double)x / N); }
        fprintf(f, "\n"); } }
    fclose(f);

    /* B: S4, P(deflection) over (c, eps), T_hold = 5 s */
    snprintf(path, sizeof path, "%s/sim_B_offset_speed_S4.csv", argv[1]); f = fopen(path, "w");
    fprintf(f, "c_m,eps_pct,p\n");
    for (int ci = 0; ci <= 60; ci++) for (int e = -60; e <= 60; e++) {
        double c = ci * 0.005, eps = e * 0.0025; int h = 0, N = 20000;
        for (int r = 0; r < N; r++) h += isolated(3, c, eps, 5.0);
        fprintf(f, "%.3f,%.2f,%.5f\n", c, eps * 100, (double)h / N);
    }
    fclose(f);

    /* C: streams of 300 units, P(correct sorting) vs mean feed interval */
    snprintf(path, sizeof path, "%s/sim_C_streams.csv", argv[1]); f = fopen(path, "w");
    fprintf(f, "t_hold,mean_interval_s,units_per_h,p_correct,p_missed_by_cooldown\n");
    const double TH[3] = {3.0, 5.0, 8.0};
    for (int h = 0; h < 3; h++) for (int m = 0; m <= 44; m++) {
        double mi = 1.0 + 0.25 * m; long ok = 0, ms = 0; int R = 400, n = 300;
        for (int r = 0; r < R; r++) { int x; ok += stream(n, mi, TH[h], 0.20, &x); ms += x; }
        fprintf(f, "%.1f,%.2f,%.0f,%.5f,%.5f\n", TH[h], mi, 3600.0 / mi, (double)ok / (R * n), (double)ms / (R * n));
    }
    fclose(f);
    /* D: sensitivity of the headline results to the assumed distributions */
    snprintf(path, sizeof path, "%s/sim_D_sensitivity.csv", argv[1]); f = fopen(path, "w");
    fprintf(f, "scenario,S4_lo_pct,S4_hi_pct,S3_lo_pct,S3_hi_pct,rate99_T3,rate99_T5,rate99_T8\n");
    struct { const char *name; double sig, dmax, tlo, thi, c, mix[4]; } SC[] = {
        {"baseline",            0.010, 0.65, 0.20, 0.30, 0.20, {.25,.25,.25,.25}},
        {"speed scatter 0.5%",  0.005, 0.65, 0.20, 0.30, 0.20, {.25,.25,.25,.25}},
        {"speed scatter 2%",    0.020, 0.65, 0.20, 0.30, 0.20, {.25,.25,.25,.25}},
        {"dispatch delay <=0.3 s", 0.010, 0.30, 0.20, 0.30, 0.20, {.25,.25,.25,.25}},
        {"dispatch delay <=1.0 s", 0.010, 1.00, 0.20, 0.30, 0.20, {.25,.25,.25,.25}},
        {"servo travel 0.15-0.25 s", 0.010, 0.65, 0.15, 0.25, 0.20, {.25,.25,.25,.25}},
        {"servo travel 0.25-0.40 s", 0.010, 0.65, 0.25, 0.40, 0.20, {.25,.25,.25,.25}},
        {"contact offset 0.15 m", 0.010, 0.65, 0.20, 0.30, 0.15, {.25,.25,.25,.25}},
        {"contact offset 0.25 m", 0.010, 0.65, 0.20, 0.30, 0.25, {.25,.25,.25,.25}},
        {"mix 50% to S4",       0.010, 0.65, 0.20, 0.30, 0.20, {1/6.,1/6.,1/6.,.5}},
        {"mix 50% to S1",       0.010, 0.65, 0.20, 0.30, 0.20, {.5,1/6.,1/6.,1/6.}},
    };
    for (unsigned q = 0; q < sizeof SC / sizeof SC[0]; q++) {
        SIGMA_V = SC[q].sig; DELTA_MAX = SC[q].dmax; TAU_LO = SC[q].tlo; TAU_HI = SC[q].thi; C_OFF = SC[q].c;
        memcpy(MIX, SC[q].mix, sizeof MIX);
        double lo[2] = {99, 99}, hi[2] = {-99, -99}; int sts[2] = {3, 2};
        for (int z = 0; z < 2; z++) for (int e = -80; e <= 60; e++) {
            double eps = e * 0.0025; int x = 0, N = 50000;
            for (int r = 0; r < N; r++) x += isolated(sts[z], C_OFF, eps, 5.0);
            if ((double)x / N >= 0.99) { if (eps * 100 < lo[z]) lo[z] = eps * 100; if (eps * 100 > hi[z]) hi[z] = eps * 100; }
        }
        double rate[3]; const double TH3[3] = {3.0, 5.0, 8.0};
        for (int h = 0; h < 3; h++) { rate[h] = 0;
            for (int m = 0; m <= 60; m++) { double mi = 2.0 + 0.25 * m; long ok = 0; int R = 200, n = 300, x;
                for (int r = 0; r < R; r++) ok += stream(n, mi, TH3[h], C_OFF, &x);
                if ((double)ok / (R * n) >= 0.99) { rate[h] = 3600.0 / mi; break; } } }
        fprintf(f, "%s,%.2f,%.2f,%.2f,%.2f,%.0f,%.0f,%.0f\n", SC[q].name, lo[0], hi[0], lo[1], hi[1], rate[0], rate[1], rate[2]);
        fflush(f);
    }
    fclose(f);
    return 0;
}
