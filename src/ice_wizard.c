/*
 * ice_wizard - LADSPA plugin recreating the ICEpower "ICEsound" speaker tuning
 * that ASUS Audio Wizard applies on the ROG GL553VD under Windows.
 *
 * Same processing as Windows (verified against ICEpower's own code running in an
 * emulator): ICEsound MFX stage = profile gain, EFX stage = parametric EQ with
 * ICEsound's exact biquads, then the output is clamped to full scale (Windows
 * does not run ICEsound's limiter on a stereo speaker endpoint).
 *
 * Optional "Clip protection" replaces the clamp with a look-ahead limiter that
 * uses the tuning's own limiter settings, for clean sound at very high volume.
 *
 * Ports: in L/R, out L/R, Profile (0..5), Output (0 speaker, 1 headphone,
 *        2 line out), Bypass, Latency (out), Clip protection.
 */
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include "ladspa_min.h"
#include "ice_tables.h"

#define P_IN_L 0
#define P_IN_R 1
#define P_OUT_L 2
#define P_OUT_R 3
#define P_PROFILE 4
#define P_OUTPUT 5
#define P_BYPASS 6
#define P_LATENCY 7
#define P_PROTECT 8
#define NPORTS 9

#define MAXLA 8192          /* max look-ahead samples */
#define FADE_MS 40.0

/* ICEsound runs float32 direct-form-II biquads; we do exactly the same arithmetic */
typedef struct { float v1, v2; } bq_state;

typedef struct {
    int out, prof;                  /* table indices */
    bq_state st[2][ICE_MAXB];
    bq_state mb_lp, mb_hp;          /* mid-band boost filters */
} chain_t;

typedef struct {
    LADSPA_Data *port[NPORTS];
    double fs;
    int ri;                         /* rate index into tables */
    chain_t cur, old;
    int fading, fade_len, fade_pos;
    int bypass_prev;
    int fresh;                      /* first run after activate: no crossfade */
    /* limiter */
    int la;                         /* look-ahead length (samples) */
    float dl[2][MAXLA];             /* audio delay */
    float gmin_buf[MAXLA];          /* window of released targets */
    int dq_idx[MAXLA];              /* monotonic deque for sliding-window minimum */
    float dq_val[MAXLA];
    int dq_head, dq_len;
    long t;
    double avg_buf[MAXLA];
    double avg_sum;
    int pos;
    double env;                     /* released target gain */
    double rel_coef;
    float ceiling;
    int lim_on;
} wiz_t;

static int clampi(float v, int lo, int hi)
{
    int i = (int)lrintf(v);
    return i < lo ? lo : i > hi ? hi : i;
}

static void chain_reset(chain_t *c)
{
    memset(c->st, 0, sizeof c->st);
    memset(&c->mb_lp, 0, sizeof c->mb_lp);
    memset(&c->mb_hp, 0, sizeof c->mb_hp);
}

/* one ICEsound biquad: k = a1 a2 b0 b1 b2 (same operation order as ICEsoundAPO64.dll) */
static inline float bq(const float *k, bq_state *s, float in)
{
    float v = in - s->v1 * k[0];
    v = v - s->v2 * k[1];
    float y = s->v1 * k[3];
    y = y + v * k[2];
    y = y + s->v2 * k[4];
    s->v2 = s->v1;
    s->v1 = v;
    return y;
}

/* Windows chain: MFX = [mid-band boost] -> profile gain ; EFX = parametric EQ */
static inline void run_chain(const wiz_t *w, chain_t *c, float *l, float *r)
{
    const ice_profile_t *p = &ice_tab[c->out][c->prof];
    float L = *l, R = *r;
    if (p->mb_on) {
        float m = (L + R) * 0.5f, sd = (L - R) * 0.5f;
        float band = bq(p->mb_hp[w->ri], &c->mb_hp, bq(p->mb_lp[w->ri], &c->mb_lp, m));
        float mm = band * p->mb_gain + (m - band);
        L = sd + mm;
        R = mm - sd;
    }
    L = L * p->gain;
    R = R * p->gain;
    int n = p->nb[0][w->ri];
    for (int b = 0; b < n; b++) L = bq(p->co[0][w->ri][b], &c->st[0][b], L);
    n = p->nb[1][w->ri];
    for (int b = 0; b < n; b++) R = bq(p->co[1][w->ri][b], &c->st[1][b], R);
    *l = L;
    *r = R;
}

static void setup_limiter(wiz_t *w)
{
    const ice_profile_t *p = &ice_tab[w->cur.out][w->cur.prof];
    int la = (int)lrint(p->lim_attack * w->fs);
    if (la < 1) la = 1;
    if (la > MAXLA) la = MAXLA;
    if (la != w->la) {
        memset(w->dl, 0, sizeof w->dl);
        for (int i = 0; i < MAXLA; i++) { w->gmin_buf[i] = 1.0f; w->avg_buf[i] = 1.0; }
        w->avg_sum = la;
        w->pos = 0;
        w->dq_head = 0; w->dq_len = 0; w->t = 0;
        w->la = la;
    }
    w->ceiling = p->lim_ceiling;
    w->lim_on = p->lim_on;
    w->rel_coef = 1.0 - exp(-1.0 / (p->lim_release * w->fs));
}

static LADSPA_Handle instantiate(const LADSPA_Descriptor *d, unsigned long rate)
{
    (void)d;
    wiz_t *w = calloc(1, sizeof *w);
    if (!w) return NULL;
    w->fs = (double)rate;
    int best = 0;
    for (int i = 1; i < ICE_NRATE; i++)
        if (fabs((double)ice_rates[i] - w->fs) < fabs((double)ice_rates[best] - w->fs)) best = i;
    w->ri = best;
    w->cur.out = 0; w->cur.prof = 4;             /* Soundspace on speakers */
    w->env = 1.0;
    w->la = -1;
    w->fade_len = (int)(FADE_MS * 0.001 * w->fs);
    setup_limiter(w);
    return w;
}

static void connect_port(LADSPA_Handle h, unsigned long port, LADSPA_Data *data)
{
    ((wiz_t *)h)->port[port] = data;
}

static void activate(LADSPA_Handle h)
{
    wiz_t *w = h;
    chain_reset(&w->cur);
    w->fading = 0;
    w->env = 1.0;
    w->la = -1;
    w->fresh = 1;
    setup_limiter(w);
}

static void run(LADSPA_Handle h, unsigned long n)
{
    wiz_t *w = h;
    const LADSPA_Data *inl = w->port[P_IN_L], *inr = w->port[P_IN_R];
    LADSPA_Data *outl = w->port[P_OUT_L], *outr = w->port[P_OUT_R];
    int prof = w->port[P_PROFILE] ? clampi(*w->port[P_PROFILE], 0, ICE_NPROF - 1) : w->cur.prof;
    int out = w->port[P_OUTPUT] ? clampi(*w->port[P_OUTPUT], 0, ICE_NOUT - 1) : w->cur.out;
    int bypass = w->port[P_BYPASS] ? (*w->port[P_BYPASS] > 0.5f) : 0;
    int protect = w->port[P_PROTECT] ? (*w->port[P_PROTECT] > 0.5f) : 0;

    if (w->port[P_LATENCY]) *w->port[P_LATENCY] = (LADSPA_Data)w->la;

    if (w->fresh) {
        w->fresh = 0;
        if (prof != w->cur.prof || out != w->cur.out) {
            w->cur.prof = prof;
            w->cur.out = out;
            chain_reset(&w->cur);
            setup_limiter(w);
        }
    } else if (prof != w->cur.prof || out != w->cur.out) {
        w->old = w->cur;                        /* keep filter memory for the fade-out */
        w->cur.prof = prof;
        w->cur.out = out;
        chain_reset(&w->cur);
        w->fading = 1;
        w->fade_pos = 0;
        setup_limiter(w);
    }

    for (unsigned long i = 0; i < n; i++) {
        float xl = inl[i], xr = inr[i];
        float yl = xl, yr = xr;
        if (!bypass) {
            run_chain(w, &w->cur, &yl, &yr);
            if (w->fading) {
                float t = (float)w->fade_pos / (float)w->fade_len;
                float ol = xl, orr = xr;
                run_chain(w, &w->old, &ol, &orr);
                yl = t * yl + (1.0f - t) * ol;
                yr = t * yr + (1.0f - t) * orr;
                if (++w->fade_pos >= w->fade_len) w->fading = 0;
            }
        }

        /* look-ahead limiter (always runs so latency stays constant) */
        double peak = fabs(yl) > fabs(yr) ? fabs(yl) : fabs(yr);
        double target = 1.0;
        if (protect && !bypass && peak > w->ceiling) target = w->ceiling / peak;
        /* instant attack, exponential release */
        if (target < w->env) w->env = target;
        else w->env += (target - w->env) * w->rel_coef;
        int la = w->la, p = w->pos;
        /* sliding-window minimum over the last `la` values (monotonic deque, O(1)) */
        {
            float v = (float)w->env;
            while (w->dq_len > 0 && w->dq_val[(w->dq_head + w->dq_len - 1) % MAXLA] >= v) w->dq_len--;
            int tail = (w->dq_head + w->dq_len) % MAXLA;
            w->dq_val[tail] = v; w->dq_idx[tail] = (int)(w->t % 0x40000000);
            w->dq_len++;
            while ((int)(w->t % 0x40000000) - w->dq_idx[w->dq_head] >= la && w->dq_len > 1) {
                w->dq_head = (w->dq_head + 1) % MAXLA; w->dq_len--;
            }
            w->t++;
        }
        double gmin = w->dq_val[w->dq_head];
        w->avg_sum += gmin - w->avg_buf[p];      /* box smoothing -> no clicks */
        w->avg_buf[p] = gmin;
        double g = w->avg_sum / la;
        double dl = w->dl[0][p], dr = w->dl[1][p];
        w->dl[0][p] = (float)yl;
        w->dl[1][p] = (float)yr;
        w->pos = (p + 1) % la;
        double ol = dl * g, orr = dr * g;
        if (protect && !bypass) {               /* never exceed the limiter ceiling */
            if (ol > w->ceiling) ol = w->ceiling; else if (ol < -w->ceiling) ol = -w->ceiling;
            if (orr > w->ceiling) orr = w->ceiling; else if (orr < -w->ceiling) orr = -w->ceiling;
        } else if (!bypass) {                   /* Windows: output clamped to full scale */
            if (ol > 1.0) ol = 1.0; else if (ol < -1.0) ol = -1.0;
            if (orr > 1.0) orr = 1.0; else if (orr < -1.0) orr = -1.0;
        }
        outl[i] = (LADSPA_Data)ol;
        outr[i] = (LADSPA_Data)orr;
    }
}

static void cleanup(LADSPA_Handle h) { free(h); }

static const char *const port_names[NPORTS] = {
    "In L", "In R", "Out L", "Out R", "Profile", "Output", "Bypass", "Latency", "Clip protection"
};
static const LADSPA_PortDescriptor port_desc[NPORTS] = {
    LADSPA_PORT_INPUT | LADSPA_PORT_AUDIO, LADSPA_PORT_INPUT | LADSPA_PORT_AUDIO,
    LADSPA_PORT_OUTPUT | LADSPA_PORT_AUDIO, LADSPA_PORT_OUTPUT | LADSPA_PORT_AUDIO,
    LADSPA_PORT_INPUT | LADSPA_PORT_CONTROL, LADSPA_PORT_INPUT | LADSPA_PORT_CONTROL,
    LADSPA_PORT_INPUT | LADSPA_PORT_CONTROL, LADSPA_PORT_OUTPUT | LADSPA_PORT_CONTROL,
    LADSPA_PORT_INPUT | LADSPA_PORT_CONTROL
};
static const LADSPA_PortRangeHint port_hints[NPORTS] = {
    {0, 0, 0}, {0, 0, 0}, {0, 0, 0}, {0, 0, 0},
    {LADSPA_HINT_BOUNDED_BELOW | LADSPA_HINT_BOUNDED_ABOVE | LADSPA_HINT_INTEGER | LADSPA_HINT_DEFAULT_HIGH, 0, 5},
    {LADSPA_HINT_BOUNDED_BELOW | LADSPA_HINT_BOUNDED_ABOVE | LADSPA_HINT_INTEGER | LADSPA_HINT_DEFAULT_MINIMUM, 0, 2},
    {LADSPA_HINT_TOGGLED | LADSPA_HINT_DEFAULT_0, 0, 1},
    {0, 0, 0},
    {LADSPA_HINT_TOGGLED | LADSPA_HINT_DEFAULT_0, 0, 1}
};

static const LADSPA_Descriptor desc = {
    0x4c1c3d01, "ice_wizard", LADSPA_PROPERTY_HARD_RT_CAPABLE,
    "ROG Audio Wizard (ICEsound GL553VD tuning)", "rog-audio-wizard", "GPL-3.0-or-later",
    NPORTS, port_desc, port_names, port_hints, NULL,
    instantiate, connect_port, activate, run, NULL, NULL, NULL, cleanup
};

const LADSPA_Descriptor *ladspa_descriptor(unsigned long index)
{
    return index == 0 ? &desc : NULL;
}
