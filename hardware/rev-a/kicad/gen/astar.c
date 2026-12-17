/* Grid A* for route.py (two routing layers, 8-way moves, vias, turn penalty, soft costs).
 * Built by route.py:  gcc -O2 -shared -fPIC -o astar.so astar.c
 *
 * State s = layer * N + j * nx + i, with N = nx * ny, layer < nl.
 *   lcost[nl] extra cost per step on each layer (e.g. to keep tracks off a plane layer), may be NULL
 *   tblk[nl*N] 1 = a track centre may not stand here
 *   vblk[N]   1 = no via here
 *   cost[2N]  extra cost to enter (negotiated congestion), may be NULL
 *   vcost[N]  extra cost of a via here, may be NULL
 *   src[2N], tgt[2N]  start / goal flags
 * Returns the path length written to out (start .. goal), 0 if none found, -1 if out is too small.
 */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>

typedef struct { float f; int32_t s; } item;

static item *heap; static int hn, hcap;

static void push(float f, int32_t s) {
    if (hn == hcap) { hcap = hcap ? hcap * 2 : 1 << 16; heap = realloc(heap, sizeof(item) * hcap); }
    int k = hn++;
    while (k > 0) {
        int p = (k - 1) >> 1;
        if (heap[p].f <= f) break;
        heap[k] = heap[p]; k = p;
    }
    heap[k].f = f; heap[k].s = s;
}

static item pop(void) {
    item top = heap[0], last = heap[--hn];
    int k = 0;
    for (;;) {
        int c = 2 * k + 1;
        if (c >= hn) break;
        if (c + 1 < hn && heap[c + 1].f < heap[c].f) c++;
        if (heap[c].f >= last.f) break;
        heap[k] = heap[c]; k = c;
    }
    heap[k] = last;
    return top;
}

static const int DI[8] = {1, 1, 0, -1, -1, -1, 0, 1};
static const int DJ[8] = {0, 1, 1, 1, 0, -1, -1, -1};

int astar(int nx, int ny, int nl, const float *lcost, const uint8_t *tblk, const uint8_t *vblk, const float *cost, const float *vcost,
          const uint8_t *src, const uint8_t *tgt, int via_target, int allow_via, int layers,
          float via_cost, float turn, float hw, int ti0, int tj0, int ti1, int tj1,
          int max_exp, int32_t *out, int out_cap)
{
    const int N = nx * ny, S = nl * N;
    float *g = malloc(sizeof(float) * S);
    int32_t *came = malloc(sizeof(int32_t) * S);
    int8_t *dir = malloc(S);
    uint8_t *closed = calloc(S, 1);
    for (int k = 0; k < S; k++) g[k] = INFINITY;
    hn = 0;
    const float D = 1.41421356f;

#define H(c) ({ int _i = (c) % nx, _j = (c) / nx; \
    int _dx = _i < ti0 ? ti0 - _i : (_i > ti1 ? _i - ti1 : 0); \
    int _dy = _j < tj0 ? tj0 - _j : (_j > tj1 ? _j - tj1 : 0); \
    int _a = _dx > _dy ? _dx : _dy, _b = _dx > _dy ? _dy : _dx; \
    hw * (_a + 0.41421356f * _b); })

    for (int s = 0; s < S; s++) {
        if (!src[s]) continue;
        int L = s / N;
        if (!((layers >> L) & 1) || tblk[s]) continue;
        g[s] = 0; came[s] = -1; dir[s] = -1;
        push(H(s % N), s);
    }
    int found = -1, exp = 0;
    while (hn) {
        item it = pop();
        int s = it.s;
        if (closed[s]) continue;
        closed[s] = 1;
        int L = s / N, c = s % N;
        if (tgt[s] || (via_target && !vblk[c])) { found = s; break; }
        if (++exp > max_exp) break;
        int i = c % nx, j = c / nx, d0 = dir[s];
        float gs = g[s];
        for (int k = 0; k < 8; k++) {
            int ii = i + DI[k], jj = j + DJ[k];
            if (ii < 0 || jj < 0 || ii >= nx || jj >= ny) continue;
            int ns = L * N + jj * nx + ii;
            if (tblk[ns] || closed[ns]) continue;
            float ng = gs + ((k & 1) ? D : 1.0f) * (1.0f + (lcost ? lcost[L] : 0.0f));
            if (d0 >= 0 && d0 != k) { int t = abs(d0 - k); if (t > 4) t = 8 - t; ng += turn * t; }
            if (cost) ng += cost[ns];
            if (ng < g[ns]) { g[ns] = ng; came[ns] = s; dir[ns] = k; push(ng + H(jj * nx + ii), ns); }
        }
        if (allow_via && !vblk[c]) {
            for (int L2 = 0; L2 < nl; L2++) {
                if (L2 == L || !((layers >> L2) & 1)) continue;
                int ns = L2 * N + c;
                if (tblk[ns] || closed[ns]) continue;
                float ng = gs + via_cost + (cost ? cost[ns] : 0) + (vcost ? vcost[c] : 0);
                if (ng < g[ns]) { g[ns] = ng; came[ns] = s; dir[ns] = -1; push(ng + H(c), ns); }
            }
        }
    }
    int n = 0;
    if (found >= 0) {
        for (int s = found; s >= 0; s = came[s]) n++;
        if (n > out_cap) n = -1;
        else { int k = n; for (int s = found; s >= 0; s = came[s]) out[--k] = s; }
    } else n = 0;
    free(g); free(came); free(dir); free(closed);
    return n;
}
