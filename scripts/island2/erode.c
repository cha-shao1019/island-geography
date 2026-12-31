// 水滴式水力侵蝕（Beyer 2015 的做法），給 gen.py 用。
// 用法：erode in.f32 out.f32 N drops seed mask.f32
// mask：0~1，0 的地方不侵蝕（海、設計好的特殊地形）
#include <stdio.h>
#include <stdlib.h>
#include <math.h>
#include <stdint.h>

static uint64_t s;
static inline float rnd(void){ s ^= s << 13; s ^= s >> 7; s ^= s << 17; return (s >> 11) * (1.0f / 9007199254740992.0f); }

int main(int argc, char **argv){
  if (argc < 7) { fprintf(stderr, "usage\n"); return 1; }
  int N = atoi(argv[3]); long drops = atol(argv[4]); s = 88172645463325252ULL ^ (uint64_t)atol(argv[5]);
  float *H = malloc(sizeof(float) * N * N), *M = malloc(sizeof(float) * N * N);
  FILE *f = fopen(argv[1], "rb"); fread(H, 4, (size_t)N * N, f); fclose(f);
  f = fopen(argv[6], "rb"); fread(M, 4, (size_t)N * N, f); fclose(f);
  const float inertia = 0.06f, capK = 5.0f, minCap = 0.01f, dep = 0.25f, ero = 0.35f, evap = 0.012f, grav = 6.0f;
  const int R = 3, life = 90;
  // 侵蝕刷（半徑 R 的權重）
  int bw = 2 * R + 1; float brush[49]; float bs = 0;
  for (int j = -R; j <= R; j++) for (int i = -R; i <= R; i++) { float w = fmaxf(0, R - sqrtf(i * i + j * j)); brush[(j + R) * bw + i + R] = w; bs += w; }
  for (int k = 0; k < bw * bw; k++) brush[k] /= bs;
  for (long d = 0; d < drops; d++) {
    float x = rnd() * (N - 3) + 1, y = rnd() * (N - 3) + 1, dx = 0, dy = 0, sp = 1, w = 1, sed = 0;
    int i0 = (int)x, j0 = (int)y; if (M[j0 * N + i0] < 0.05f) continue;
    for (int t = 0; t < life; t++) {
      int ix = (int)x, iy = (int)y; float fx = x - ix, fy = y - iy; int k = iy * N + ix;
      float h00 = H[k], h10 = H[k + 1], h01 = H[k + N], h11 = H[k + N + 1];
      float gx = (h10 - h00) * (1 - fy) + (h11 - h01) * fy, gy = (h01 - h00) * (1 - fx) + (h11 - h10) * fx;
      float h = h00 * (1 - fx) * (1 - fy) + h10 * fx * (1 - fy) + h01 * (1 - fx) * fy + h11 * fx * fy;
      dx = dx * inertia - gx * (1 - inertia); dy = dy * inertia - gy * (1 - inertia);
      float l = sqrtf(dx * dx + dy * dy); if (l < 1e-6f) { float a = rnd() * 6.2832f; dx = cosf(a); dy = sinf(a); } else { dx /= l; dy /= l; }
      x += dx; y += dy;
      if (x < 1 || y < 1 || x >= N - 2 || y >= N - 2) break;
      int nx = (int)x, ny = (int)y; float nfx = x - nx, nfy = y - ny; int nk = ny * N + nx;
      float nh = H[nk] * (1 - nfx) * (1 - nfy) + H[nk + 1] * nfx * (1 - nfy) + H[nk + N] * (1 - nfx) * nfy + H[nk + N + 1] * nfx * nfy;
      float m = M[k]; if (nh < 0 && h < 0) break;                     // 進到海裡
      float dh = nh - h;
      float cap = fmaxf(-dh * sp * w * capK, minCap);
      if (sed > cap || dh > 0) {
        float a = dh > 0 ? fminf(dh, sed) : (sed - cap) * dep;
        sed -= a;
        H[k] += a * (1 - fx) * (1 - fy); H[k + 1] += a * fx * (1 - fy); H[k + N] += a * (1 - fx) * fy; H[k + N + 1] += a * fx * fy;
      } else {
        float a = fminf((cap - sed) * ero, -dh) * m;
        for (int bj = -R; bj <= R; bj++) for (int bi = -R; bi <= R; bi++) {
          int xx = ix + bi, yy = iy + bj; if (xx < 0 || yy < 0 || xx >= N || yy >= N) continue;
          float wgt = brush[(bj + R) * bw + bi + R]; if (wgt <= 0) continue;
          int kk = yy * N + xx; float take = a * wgt * M[kk]; H[kk] -= take; sed += take;
        }
      }
      sp = sqrtf(fmaxf(0, sp * sp - dh * grav)); w *= (1 - evap);
    }
  }
  f = fopen(argv[2], "wb"); fwrite(H, 4, (size_t)N * N, f); fclose(f);
  return 0;
}
