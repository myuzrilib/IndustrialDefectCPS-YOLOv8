/* Monte Carlo simulation of the open-loop actuation timing of the sorting cell.
 *
 * Timing model (manuscript Eqs. 1-3):
 *   t_rel = t0 + (d_i - d_off) / v_hat                       scheduled release
 *   t_c   = (arrival at trigger) + (d_i - c) / v             contact time at station i
 *   dispatch = t_rel + delta                                 delta: dispatch delay
 *   deflection requires  t_disp + tau_s <= t_c <= t_disp + T_hold
 *
 * Dispatch delay. The host runs one loop: it reads a frame, checks the trigger, runs
 * inference when triggered, and checks the command queue once per iteration. A command
 * whose release time falls inside an inference therefore waits until that inference
 * (and the frame save that follows it) has finished; otherwise it waits at most one
 * loop period. Inference durations are drawn from the latencies measured on the host
 * laptop (latency_results.csv, column total_ms).
 *
 * Isolated events (experiments A, A2, B) use the probability that a release falls
 * inside an inference at the nominal feed interval, q = E[T_inf] / I_NOM. Streams
 * (experiment C) simulate the inference windows explicitly, including the delayed
 * detection of a workpiece that reaches the trigger zone while an inference runs.
 *
 * Experiment V checks the code against the closed-form limits of Eq. (3).
 *
 * Usage: timing_mc <outdir> <latency_results.csv>
 */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>

static const double V_HAT = 0.0467;   /* m/s, host belt-speed constant         */
static const double D_OFF = 0.30;     /* m, trigger offset                      */
static const double D[4] = {0.50, 1.00, 1.50, 2.00}; /* m, station distances    */
static const double R_BALL = 0.035;   /* m, workpiece radius                    */
static const double COOLDOWN = 2.0;   /* s, trigger cooldown                    */
static const double I_NOM = 6.0;      /* s, nominal feed interval (isolated runs) */
static double LOOP = 0.05;            /* s, loop period without inference       */
static double TAU_LO = 0.20, TAU_HI = 0.30; /* s, servo travel time             */
static double SIGMA_V = 0.01;         /* per-workpiece relative speed scatter   */
static double LAT_SCALE = 1.0;        /* scales the measured inference durations */
static int THREADED = 0;              /* 1: dispatch independent of inference   */
static double MIX[4] = {0.25, 0.25, 0.25, 0.25};

static double LAT[4096]; static int NLAT = 0; static double LAT_MEAN = 0;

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
    double u = unif(), v = unif(); if (u < 1e-300) u = 1e-300;
    return sqrt(-2.0 * log(u)) * cos(2.0 * M_PI * v);
}
static void seed(uint64_t x) {
    for (int i = 0; i < 4; i++) { x += 0x9E3779B97F4A7C15ULL; uint64_t z = x;
        z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ULL; z = (z ^ (z >> 27)) * 0x94D049BB133111EBULL;
        s[i] = z ^ (z >> 31); }
}
static inline double t_inf(void) { return LAT_SCALE * LAT[(int)(unif() * NLAT) % NLAT]; }
static inline double tau(void) { return TAU_LO + (TAU_HI - TAU_LO) * unif(); }

/* dispatch delay of an isolated event */
static inline double delta_iso(void) {
    if (!THREADED && unif() < LAT_SCALE * LAT_MEAN / I_NOM) return unif() * t_inf();
    return LOOP * unif();
}

/* one isolated event: returns 1 if deflected */
static inline int isolated(int st, double c, double eps_bias, double t_hold) {
    double v = V_HAT * (1.0 + eps_bias + SIGMA_V * gauss());
    double L = (D[st] - c) / v - (D[st] - D_OFF) / V_HAT - delta_iso();
    return L >= tau() && L <= t_hold;
}

/* ---- streams -------------------------------------------------------------- */
#define NMAX 400
typedef struct { double a, b; } iv;
static int cmpd(const void *x, const void *y) { double a = *(const double *)x, b = *(const double *)y; return (a > b) - (a < b); }
static int merge(double *cmd, int n, double t_hold, iv *out) {
    int m = 0;   /* a repeated command restarts the hold */
    for (int i = 0; i < n; i++) {
        double a = cmd[i], b = cmd[i] + t_hold;
        if (m && a <= out[m - 1].b) { if (b > out[m - 1].b) out[m - 1].b = b; }
        else { out[m].a = a; out[m].b = b; m++; }
    }
    return m;
}

static int stream(int n, double mean_iv, double t_hold, double c, int *missed) {
    static double ta[NMAX], v[NMAX], cmd[4][NMAX], tauk[NMAX], wa[NMAX], wb[NMAX], rel[NMAX];
    static int st[NMAX], det[NMAX], nc[4], nb[4];
    static iv blade[4][NMAX];
    double t = 0.0, last = -1e9, busy = -1e9; int nw = 0;
    memset(nc, 0, sizeof nc);
    for (int k = 0; k < n; k++) {
        if (k) t += mean_iv + (unif() * 2.0 - 1.0) * fmin(1.0, 0.5 * mean_iv);
        ta[k] = t;                                   /* arrival at the trigger position */
        { double u = unif(), acc = 0; st[k] = 3; for (int q = 0; q < 4; q++) { acc += MIX[q]; if (u < acc) { st[k] = q; break; } } }
        v[k] = V_HAT * (1.0 + SIGMA_V * gauss());
        tauk[k] = tau();
        double t0 = (!THREADED && t < busy) ? busy + LOOP * unif() : t + LOOP * unif(); /* frame acquired */
        det[k] = (t0 - last) >= COOLDOWN;
        if (det[k]) {
            last = t0;
            double T = t_inf();
            wa[nw] = t0; wb[nw] = t0 + T; nw++; busy = t0 + T;
            rel[k] = t0 + (D[st[k]] - D_OFF) / V_HAT;
        }
    }
    for (int k = 0; k < n; k++) if (det[k]) {
        double d = rel[k] + LOOP * unif();
        if (!THREADED) for (int w = 0; w < nw; w++) if (rel[k] >= wa[w] && rel[k] < wb[w]) { d = wb[w] + LOOP * unif(); break; }
        cmd[st[k]][nc[st[k]]++] = d;
    }
    double tau_m = 0.5 * (TAU_LO + TAU_HI);
    for (int j = 0; j < 4; j++) { qsort(cmd[j], nc[j], sizeof(double), cmpd); nb[j] = merge(cmd[j], nc[j], t_hold, blade[j]); }
    int ok = 0; *missed = 0;
    for (int k = 0; k < n; k++) {
        if (!det[k]) { (*missed)++; continue; }
        int fail = 0;
        for (int j = 0; j < st[k] && !fail; j++) {   /* interception by an upstream blade */
            double tc = ta[k] + (D[j] - c) / v[k], h = R_BALL / v[k];
            for (int b = 0; b < nb[j]; b++)
                if (tc + h >= blade[j][b].a && tc - h <= blade[j][b].b + tau_m) { fail = 1; break; }
        }
        if (!fail) {
            int j = st[k], hit = 0; double tc = ta[k] + (D[j] - c) / v[k];
            for (int b = 0; b < nb[j]; b++) if (tc >= blade[j][b].a + tauk[k] && tc <= blade[j][b].b) { hit = 1; break; }
            fail = !hit;
        }
        ok += !fail;
    }
    return ok;
}

static void band(int st, double c, double t_hold, int N, double *lo, double *hi) {
    *lo = 99; *hi = -99;
    for (int e = -80; e <= 60; e++) {
        double eps = e * 0.0025; int x = 0;
        for (int r = 0; r < N; r++) x += isolated(st, c, eps, t_hold);
        if ((double)x / N >= 0.99) { if (eps * 100 < *lo) *lo = eps * 100; if (eps * 100 > *hi) *hi = eps * 100; }
    }
}
static double rate99(double t_hold, double c, int R) {
    for (int m = 0; m <= 60; m++) { double mi = 2.0 + 0.25 * m; long ok = 0; int n = 300, x;
        for (int r = 0; r < R; r++) ok += stream(n, mi, t_hold, c, &x);
        if ((double)ok / (R * n) >= 0.99) return 3600.0 / mi; }
    return 0;
}

int main(int argc, char **argv) {
    if (argc < 3) { fprintf(stderr, "usage: %s outdir latency_results.csv\n", argv[0]); return 1; }
    FILE *f = fopen(argv[2], "r"); char line[512];
    if (!f) { perror(argv[2]); return 1; }
    if (!fgets(line, sizeof line, f)) return 1;
    while (fgets(line, sizeof line, f) && NLAT < 4096) {   /* call,frame,inference_ms,frame_save_ms,total_ms */
        char *p = strrchr(line, ','); if (p) { LAT[NLAT] = atof(p + 1) / 1000.0; LAT_MEAN += LAT[NLAT]; NLAT++; }
    }
    fclose(f); LAT_MEAN /= NLAT;
    fprintf(stderr, "%d latency samples, mean %.3f s\n", NLAT, LAT_MEAN);
    char path[512]; seed(20261224);

    snprintf(path, sizeof path, "%s/sim_A_speed_error.csv", argv[1]); f = fopen(path, "w");
    fprintf(f, "eps_pct,S1,S2,S3,S4\n");
    for (int e = -60; e <= 60; e++) { double eps = e * 0.0025; fprintf(f, "%.2f", eps * 100);
        for (int i = 0; i < 4; i++) { int h = 0, N = 200000; for (int r = 0; r < N; r++) h += isolated(i, 0.20, eps, 5.0); fprintf(f, ",%.5f", (double)h / N); }
        fprintf(f, "\n"); }
    fclose(f);

    snprintf(path, sizeof path, "%s/sim_A2_hold_S4.csv", argv[1]); f = fopen(path, "w");
    fprintf(f, "eps_pct,T3,T5,T8,T5_threaded\n");
    { const double TH[3] = {3.0, 5.0, 8.0};
      for (int e = -80; e <= 60; e++) { double eps = e * 0.0025; fprintf(f, "%.2f", eps * 100);
        for (int h = 0; h < 4; h++) { THREADED = (h == 3); int x = 0, N = 200000;
            for (int r = 0; r < N; r++) x += isolated(3, 0.20, eps, h == 3 ? 5.0 : TH[h]); fprintf(f, ",%.5f", (double)x / N); }
        THREADED = 0; fprintf(f, "\n"); } }
    fclose(f);

    snprintf(path, sizeof path, "%s/sim_B_offset_speed_S4.csv", argv[1]); f = fopen(path, "w");
    fprintf(f, "c_m,eps_pct,p\n");
    for (int ci = 0; ci <= 60; ci++) for (int e = -60; e <= 60; e++) {
        double c = ci * 0.005, eps = e * 0.0025; int h = 0, N = 20000;
        for (int r = 0; r < N; r++) h += isolated(3, c, eps, 5.0);
        fprintf(f, "%.3f,%.2f,%.5f\n", c, eps * 100, (double)h / N); }
    fclose(f);

    snprintf(path, sizeof path, "%s/sim_C_streams.csv", argv[1]); f = fopen(path, "w");
    fprintf(f, "t_hold,mean_interval_s,units_per_h,p_correct,p_missed_by_cooldown\n");
    { const double TH[3] = {3.0, 5.0, 8.0};
      for (int h = 0; h < 3; h++) for (int m = 0; m <= 44; m++) {
        double mi = 1.0 + 0.25 * m; long ok = 0, ms = 0; int R = 400, n = 300;
        for (int r = 0; r < R; r++) { int x; ok += stream(n, mi, TH[h], 0.20, &x); ms += x; }
        fprintf(f, "%.1f,%.2f,%.0f,%.5f,%.5f\n", TH[h], mi, 3600.0 / mi, (double)ok / (R * n), (double)ms / (R * n)); } }
    fclose(f);

    snprintf(path, sizeof path, "%s/sim_D_sensitivity.csv", argv[1]); f = fopen(path, "w");
    fprintf(f, "scenario,S4_lo_pct,S4_hi_pct,rate99_T3,rate99_T5,rate99_T8\n");
    struct { const char *name; double sig, loop, ls, tlo, thi, c; int thr; double mix[4]; } SC[] = {
        {"baseline",                 0.010, 0.05, 1.0, 0.20, 0.30, 0.20, 0, {.25,.25,.25,.25}},
        {"speed scatter 0.5%",       0.005, 0.05, 1.0, 0.20, 0.30, 0.20, 0, {.25,.25,.25,.25}},
        {"speed scatter 2%",         0.020, 0.05, 1.0, 0.20, 0.30, 0.20, 0, {.25,.25,.25,.25}},
        {"inference 0.5x measured",  0.010, 0.05, 0.5, 0.20, 0.30, 0.20, 0, {.25,.25,.25,.25}},
        {"inference 1.5x measured",  0.010, 0.05, 1.5, 0.20, 0.30, 0.20, 0, {.25,.25,.25,.25}},
        {"loop period 0.1 s",        0.010, 0.10, 1.0, 0.20, 0.30, 0.20, 0, {.25,.25,.25,.25}},
        {"servo travel 0.25-0.40 s", 0.010, 0.05, 1.0, 0.25, 0.40, 0.20, 0, {.25,.25,.25,.25}},
        {"contact offset 0.15 m",    0.010, 0.05, 1.0, 0.20, 0.30, 0.15, 0, {.25,.25,.25,.25}},
        {"contact offset 0.25 m",    0.010, 0.05, 1.0, 0.20, 0.30, 0.25, 0, {.25,.25,.25,.25}},
        {"mix 50% to S4",            0.010, 0.05, 1.0, 0.20, 0.30, 0.20, 0, {1/6.,1/6.,1/6.,.5}},
        {"dispatch in separate thread", 0.010, 0.05, 1.0, 0.20, 0.30, 0.20, 1, {.25,.25,.25,.25}},
    };
    for (unsigned q = 0; q < sizeof SC / sizeof SC[0]; q++) {
        SIGMA_V = SC[q].sig; LOOP = SC[q].loop; LAT_SCALE = SC[q].ls; TAU_LO = SC[q].tlo; TAU_HI = SC[q].thi; THREADED = SC[q].thr;
        memcpy(MIX, SC[q].mix, sizeof MIX);
        double lo, hi; band(3, SC[q].c, 5.0, 50000, &lo, &hi);
        fprintf(f, "%s,%.2f,%.2f,%.0f,%.0f,%.0f\n", SC[q].name, lo, hi,
                rate99(3.0, SC[q].c, 200), rate99(5.0, SC[q].c, 200), rate99(8.0, SC[q].c, 200));
        fflush(f);
    }
    fclose(f);
    /* V: verification against the closed-form limits of Eq. (3): no scatter, no
       dispatch delay, fixed servo travel time 0.3 s. Run last so that it does not
       change the random streams of A-D. */
    snprintf(path, sizeof path, "%s/sim_V_verification.csv", argv[1]); f = fopen(path, "w");
    fprintf(f, "station,analytic_lo_pct,analytic_hi_pct,sim_lo_pct,sim_hi_pct\n");
    SIGMA_V = 0; LOOP = 0; LAT_SCALE = 0; TAU_LO = TAU_HI = 0.30; THREADED = 0;
    for (int i = 0; i < 4; i++) {
        double c = 0.20, tr = (D[i] - D_OFF) / V_HAT;
        /* L(eps) = (d-c)/(v_hat (1+eps)) - tr ; tau <= L <= T_hold */
        double a_lo = (D[i] - c) / (V_HAT * (tr + 5.0)) - 1.0, a_hi = (D[i] - c) / (V_HAT * (tr + 0.30)) - 1.0;
        double lo = 99, hi = -99;
        for (int e = -3000; e <= 3000; e++) { double eps = e * 0.0001;
            if (isolated(i, c, eps, 5.0)) { if (eps < lo) lo = eps; if (eps > hi) hi = eps; } }
        fprintf(f, "S%d,%.3f,%.3f,%.3f,%.3f\n", i + 1, a_lo * 100, a_hi * 100, lo * 100, hi * 100);
    }
    fclose(f);
    return 0;
}
