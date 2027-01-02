"""新家鄉島地形產生器（第三版做法）。

座標：x 向東、y 向北，範圍 -HALF..HALF；海平面 0。
做法：先把「設計好的高度」固定住（海岸、河床縱剖面、盆地底、沖積扇、河階與台地面、海階面），
其餘的地方交給 uplift.c 模擬造山抬升＋河流下切，山脊、支流、溝谷自己長出來，和設計地形自然相接。
輸出 out/height.f32（列 0 = 最北）、out/water.f32（河湖水面，-99 = 沒有水）、out/water.json。
用法：python3 gen.py [--n 1536]
"""
import json, math, os, subprocess, sys
import numpy as np
from scipy import ndimage as ndi
from PIL import Image, ImageDraw

def arg(k, d): return type(d)(sys.argv[sys.argv.index(k) + 1]) if k in sys.argv else d
HALF = 200.0
NF = arg("--n", 1536)
N = 1024                                  # 模擬用解析度，最後再放大到 NF
DROPS = arg("--drops", 400000)
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, "out"); os.makedirs(OUT, exist_ok=True)

xs = np.linspace(-HALF, HALF, N, dtype=np.float32)
X, Y = np.meshgrid(xs, -xs)
CELL = 2 * HALF / (N - 1)
ANG = math.radians(14)                   # 島軸往北偏東
CX, CY = -14.0, 4.0
def to_xy(u, v): return (CX + u * math.sin(ANG) + v * math.cos(ANG), CY + u * math.cos(ANG) - v * math.sin(ANG))
dXc, dYc = X - CX, Y - CY
U = dXc * math.sin(ANG) + dYc * math.cos(ANG); V = dXc * math.cos(ANG) - dYc * math.sin(ANG)

# ---------- 雜訊 ----------
def vnoise(su, sv, seed, uu=U, vv=V):
    r = np.random.default_rng(seed); g = int(500 / min(su, sv)) + 4
    grid = r.random((g, g)).astype(np.float32)
    return ndi.map_coordinates(grid, [(vv + 250) / sv, (uu + 250) / su], order=3, mode="wrap")
def fbm(su, sv, octv, seed, gain=0.5, uu=U, vv=V):
    t, a, n = 0, 1.0, 0
    for o in range(octv):
        t = t + a * vnoise(su / 2 ** o, sv / 2 ** o, seed + 17 * o, uu, vv); n += a; a *= gain
    return t / n
def ridged(su, sv, octv, seed, uu=U, vv=V):
    t, a, n, w = 0, 1.0, 0, 1
    for o in range(octv):
        r = 1 - np.abs(vnoise(su / 2 ** o, sv / 2 ** o, seed + 23 * o, uu, vv) * 2 - 1); r = r * r * w
        w = np.clip(r * 1.6, 0, 1); t = t + a * r; n += a; a *= 0.5
    return t / n
def ss(e0, e1, x): t = np.clip((x - e0) / (e1 - e0), 0, 1); return t * t * (3 - 2 * t)
def raster_poly(pts_uv, fill=1):
    img = Image.new("L", (N, N), 0); d = ImageDraw.Draw(img)
    pts = [((to_xy(u, v)[0] + HALF) / CELL, (HALF - to_xy(u, v)[1]) / CELL) for u, v in pts_uv]
    d.polygon(pts, fill=fill); return np.asarray(img) > 0
def sdf(mask):
    return (ndi.distance_transform_edt(mask) - ndi.distance_transform_edt(~mask)) * CELL
def chaikin(p, it=3, closed=True):
    p = np.asarray(p, float)
    for _ in range(it):
        q = np.roll(p, -1, 0) if closed else p[1:]
        a = p if closed else p[:-1]
        new = np.empty((len(a) * 2, 2)); new[0::2] = 0.75 * a + 0.25 * q; new[1::2] = 0.25 * a + 0.75 * q
        p = new if closed else np.vstack([p[0], new, p[-1]])
    return p
def polyline_field(xy):
    """到折線的距離、最近點的沿線比例（0=起點）。"""
    seg = np.r_[0, np.cumsum(np.hypot(*np.diff(xy, axis=0).T))]; sfrac = seg / seg[-1]
    dense = []
    for i in range(len(xy) - 1):
        k = max(2, int(np.hypot(*(xy[i + 1] - xy[i])) / (CELL * 0.5)))
        for t in np.linspace(0, 1, k, endpoint=False): dense.append((xy[i] * (1 - t) + xy[i + 1] * t, sfrac[i] * (1 - t) + sfrac[i + 1] * t))
    P = np.array([d[0] for d in dense]); S = np.array([d[1] for d in dense])
    px = np.clip(((P[:, 0] + HALF) / CELL).round().astype(int), 0, N - 1); py = np.clip(((HALF - P[:, 1]) / CELL).round().astype(int), 0, N - 1)
    m = np.ones((N, N), bool); m[py, px] = False
    lab = np.full((N, N), -1, np.int64); lab[py, px] = np.arange(len(px))
    d, (iy, ix) = ndi.distance_transform_edt(m, return_indices=True)
    return d * CELL, S[lab[iy, ix]]

n1 = fbm(70, 70, 3, 1) - 0.5
n2 = fbm(22, 22, 4, 7) - 0.5
n3 = fbm(6, 6, 4, 13) - 0.5

# ---------- 海岸 ----------
COAST = [(172, 8), (158, 36), (128, 58), (90, 68), (40, 72), (-10, 73), (-60, 70), (-108, 58), (-148, 36), (-176, 6),
         (-174, -10), (-160, -34), (-136, -62), (-110, -78), (-80, -86), (-46, -92), (-10, -96), (22, -98), (46, -102),
         (60, -116), (78, -112), (94, -96), (118, -84), (142, -62), (162, -32)]
coast_pts = chaikin(COAST, 4)
# 西岸（u<120 的負 v 側）用雜訊扭曲，東岸保持平直（斷層海岸）
land = raster_poly(coast_pts)
cd = sdf(land)
warp = 3.2 * n2 * ss(-10, 30, -V) + 6 * n1 * ss(0, 40, -V)
cd = cd + warp
LAND = cd > 0


# ---------- 河流：控制點（u, v）與縱剖面（沿河比例 → 河床高） ----------
RIVERS = {
    "main":    dict(uv=[(38, 37), (36, 28), (30, 14), (27, 0), (24, -12), (22, -26), (28, -38), (38, -44), (34, -54), (44, -62),
                        (57, -58), (62, -68), (52, -77), (60, -87), (68, -97), (70, -114)], w=(0.55, 2.6),
                    prof=[(0, 21), (.08, 15), (.2, 10), (.33, 6.6), (.5, 2.4), (.7, .9), (.85, .0), (.92, -.6), (1, -1.2)]),
    "basin":   dict(uv=[(92, 33), (98, 25), (105, 19), (110, 10), (115, -1), (122, -10), (126, -22), (138, -30), (148, -42), (158, -60)], w=(0.55, 1.9),
                    prof=[(0, 15), (.08, 11.4), (.235, 10.2), (.27, 7.6), (.36, 4.4), (.5, 3.0), (.7, 1.8), (.84, .2), (.9, -.6), (1, -1)]),
    "terrace": dict(uv=[(-54, 37), (-60, 24), (-56, 10), (-66, -4), (-61, -18), (-72, -30), (-67, -44), (-78, -57), (-78, -72), (-86, -94)], w=(0.55, 2.0),
                    prof=[(0, 19), (.12, 11), (.3, 5.4), (.5, 3.0), (.75, 1.2), (.88, -.1), (.93, -.7), (1, -1)]),
    "lagoon":  dict(uv=[(-108, 2), (-116, -16), (-113, -32), (-122, -48), (-120, -62), (-126, -76)], w=(0.35, 1.0), prof=[(0, 8), (.25, 4), (.6, 1.6), (.88, -.2), (1, -.7)]),
    "east1":   dict(uv=[(72, 42), (74, 52), (80, 60), (82, 76)], w=(0.3, 0.7), prof=[(0, 13), (.4, 5), (.72, .2), (.8, -.5), (1, -1)]),
    "east2":   dict(uv=[(-86, 38), (-92, 48), (-91, 58), (-97, 72)], w=(0.3, 0.7), prof=[(0, 12), (.4, 5), (.72, .2), (.8, -.5), (1, -1)]),
}
for r in RIVERS.values():
    r["xy"] = np.array([to_xy(u, v) for u, v in chaikin(r["uv"], 5, closed=False)])
    r["d"], r["s"] = polyline_field(r["xy"])
    p = np.array(r["prof"]); t = np.linspace(0, 1, 400)
    r["t"], r["bed"] = t, np.minimum.accumulate(ndi.gaussian_filter1d(np.interp(t, p[:, 0], p[:, 1]), 5, mode="nearest"))
def at(r, t): return r["xy"][int(np.searchsorted(r["cum"], t))]
for r in RIVERS.values():
    q = np.r_[0, np.cumsum(np.hypot(*np.diff(r["xy"], axis=0).T))]; r["cum"] = q / q[-1]

# ---------- 沖積扇：半錐體，主河出山口為扇頂 ----------
rm = RIVERS["main"]; T_APEX = .33
APEX = at(rm, T_APEX); ax2 = np.array(to_xy(38, -62)) - APEX; ax2 /= np.linalg.norm(ax2)
fd = np.hypot(X - APEX[0], Y - APEX[1]); fa = np.degrees(np.arccos(np.clip(((X - APEX[0]) * ax2[0] + (Y - APEX[1]) * ax2[1]) / np.maximum(fd, 1e-3), -1, 1)))
FR = 34 + 3 * n2
PLAIN = np.where(LAND, .25 + .22 * np.clip(cd, 0, 4) + .034 * np.clip(cd - 4, 0, 70) + .7 * n1 * ss(4, 20, cd) + .25 * n3 * ss(2, 9, cd), -9)   # 沖積平原面
fanz = PLAIN + (6.4 * np.clip(1 - fd / FR, 0, 1) ** 1.3) * ss(95, 35, fa + 16 * n2) - .1
FAN = (fd < FR) & (fanz > PLAIN + .1)
bed_fan = lambda r: np.where((r["s"] > T_APEX) & FAN, np.minimum(np.interp(r["s"], r["t"], r["bed"]), fanz - .7), np.interp(r["s"], r["t"], r["bed"]))

# ---------- 固定高度 ----------
Z = np.where(LAND, 0.0, 0.1).astype(np.float32); FIX = ~LAND
def pin(m, z):
    global Z, FIX
    m = m & LAND; Z = np.where(m, z, Z).astype(np.float32); FIX = FIX | m
# 東岸海階：兩層階面，中間被小溪切斷；寬窄隨雜訊變化
ED = cd
seg = ss(.30, .42, fbm(34, 200, 2, 77)) * ss(92, 74, np.abs(U + 4)) * (V > 34)
seg = ss(.25, .75, seg + 1.6 * n2)
near_e = np.minimum(RIVERS["east1"]["d"], RIVERS["east2"]["d"])
k_ = 1 + 1.1 * n2 + .9 * n1; e_ = ED / np.clip(k_, .55, 1.6)
pin((seg > .5) & (ED > .8) & (e_ < 10.5) & (near_e > 4 + 5 * np.abs(n2)), np.interp(e_, [0, 1.2, 4.6, 5.5, 10.5], [.6, 2.4, 2.9, 6.2, 7.0]) + .25 * n3)
# 盆地
BASIN_C = to_xy(125, -12); ba = np.arctan2(Y - BASIN_C[1], X - BASIN_C[0])
bd = np.hypot(X - BASIN_C[0], Y - BASIN_C[1]) / (1 + .2 * np.sin(2 * ba + .5) + .1 * np.sin(3 * ba + 2.1)) + 13 * n2 + 10 * n1
BR = 19; pin(bd < BR, 3.5 + 1.5 * ss(BR * .3, BR, bd) + .15 * n3)
# 台地與河階：河兩岸三層階面，外側是切割台地
rt = RIVERS["terrace"]; TC = to_xy(-65, -28)
pd = np.hypot(X - TC[0], (Y - TC[1]) * 1.2) + 12 * n2 + 10 * n1
bt = np.interp(rt["s"], rt["t"], rt["bed"]); dn = rt["d"] + 4.5 * n2 + 2 * n1
inT = pd < 27
tz = np.maximum(bt * .8, .5) + np.interp(dn, [2.2, 3.2, 6.8, 8.6, 13, 15.2, 40], [.4, 1.1, 1.25, 2.75, 2.95, 4.9, 5.3]) + .12 * n3
oe = ss(27, 17, pd); tz = PLAIN * (1 - oe) + np.maximum(tz, PLAIN) * oe                       # 台地外緣緩降到平原
pin(inT & (rt["d"] > 2.2), tz)
pin(FAN, fanz)
for r in RIVERS.values():
    w = r["w"][0] + (r["w"][1] - r["w"][0]) * r["s"]; pin(r["d"] < np.maximum(w, CELL * .8), bed_fan(r))

# ---------- 抬升速率：中央山脈（褶皺帶）、山前丘陵、盆地外緣、平原幾乎不抬升 ----------
CREST = [(168, 8), (150, 24), (122, 33), (90, 37), (52, 40), (10, 41), (-34, 40), (-80, 35), (-124, 22), (-158, 6)]
crest_xy = np.array([to_xy(u, v) for u, v in chaikin(CREST, 3, closed=False)]); dcr, scr = polyline_field(crest_xy)
east_side = V > np.interp(U, [c[0] for c in CREST][::-1], [c[1] for c in CREST][::-1])
env = np.exp(-(dcr / np.where(east_side, 24, 33)) ** 2.2) * (.35 + .65 * ss(0, .2, scr) * ss(1, .8, scr))
strike = .5 + .5 * np.cos((V + 9 * n1 + 5 * n2) / 15 * 2 * np.pi)                    # 平行山軸的褶皺：硬岩成脊、軟岩成谷
hills = np.exp(-((dcr - 40 - 14 * n1) / 11) ** 2) * ~east_side * ss(.45, .62, fbm(40, 22, 3, 51))
rim = np.exp(-((bd - BR - 9) / 6.5) ** 2) * (bd > BR)
Up = .012 + 1.15 * env * (.75 + .5 * fbm(50, 30, 3, 41)) + .34 * hills + .5 * rim
Kf = .078 * (1.35 - .7 * strike * np.clip(env * 1.5, 0, 1)) * (1 + .9 * n2 + 1.3 * n3)
H = np.where(FIX, Z, .4 + .03 * np.clip(cd, 0, 60) + 2 * env + .5 * (n3 + .5))
def evolve(H, steps, sc, D):
    for a, f in ((H, "z"), (Up, "u"), (Kf, "k")): a.astype(np.float32).tofile(f"/tmp/{f}.f32")
    FIX.astype(np.uint8).tofile("/tmp/f.u8")
    exe = "/tmp/uplift"
    if not os.path.exists(exe): subprocess.check_call(["gcc", "-O3", "-march=native", "-ffast-math", "-o", exe, os.path.join(HERE, "uplift.c"), "-lm"])
    subprocess.check_call([exe, "/tmp/z.f32", "/tmp/u.f32", "/tmp/k.f32", "/tmp/f.u8", "/tmp/o.f32", str(N), str(CELL), str(steps), str(sc), str(D)])
    return np.fromfile("/tmp/o.f32", np.float32).reshape(N, N)
H = evolve(H, arg("--steps", 130), math.tan(math.radians(41)), .06)
k = ss(-1.2, 1.2, H - PLAIN); H = np.where(LAND & ~FIX, H * k + PLAIN * (1 - k) + .6 * k * (1 - k), H)       # 沖積物填平低處，平原伸進山谷
# 水滴侵蝕補上小溝，只作用在山坡
em = (LAND & ~FIX & (H > PLAIN + 1.5)).astype(np.float32); H.astype(np.float32).tofile("/tmp/h_in.f32"); em.tofile("/tmp/m_in.f32")
subprocess.check_call(["gcc", "-O3", "-march=native", "-ffast-math", "-o", "/tmp/erode", os.path.join(HERE, "erode.c"), "-lm"])
subprocess.check_call(["/tmp/erode", "/tmp/h_in.f32", "/tmp/h_out.f32", str(N), str(arg("--drops", 260000)), "3", "/tmp/m_in.f32"])
H = ndi.gaussian_filter(np.fromfile("/tmp/h_out.f32", np.float32).reshape(N, N), .7)                                # 階崖、扇緣稍微圓滑

# ---------- 海岸與海底 ----------
H = np.where(LAND, H, -.32 * np.clip(-cd, 0, 9.8) - 13 * ss(6, 46, -cd) + 1.2 * n2 * ss(3, 12, -cd))
flat = ss(5, 1.5, ndi.gaussian_filter(H, 5))
H = np.where(LAND & (cd < 3), H * (1 - flat) + np.minimum(H, .32 * cd) * flat, H)       # 沙灘
shore = ss(3.2, 1.2, np.abs(cd)); H = H * (1 - shore) + np.where(cd < 0, .32 * cd, np.minimum(ndi.gaussian_filter(H, 2.5), .36 * cd)) * shore   # 岸線不要有格子狀鋸齒
# 潟湖與沙洲
LAGC = to_xy(-126, -78); ld = np.hypot(X - LAGC[0], Y - LAGC[1]); lz = ss(33, 24, ld + 9 * n2)
H = np.where(lz > 0, np.minimum(H, H * (1 - lz) + lz * np.maximum(-.7, -.7 + (cd - 7.5 - 6 * n2) * .45)), H)
bar = lz * np.exp(-((cd + 4.6 + 1.5 * n1) / 1.5) ** 2) * ss(1.6, 3.4, np.hypot(X - to_xy(-113, -86)[0], Y - to_xy(-113, -86)[1]))
H = np.maximum(H, np.where(bar > .05, -1.1 + 2.3 * bar + .2 * n3, -99))

# ---------- 放大到最終解析度，補細部起伏，再切出河道斷面 ----------
def up(a, o=3): return ndi.zoom(a.astype(np.float32), NF / a.shape[0], order=o, mode="nearest", grid_mode=False)
HN = up(H); fanN = up(np.where(FAN, fanz, 99), 1)
R2 = {k: (r["xy"], r) for k, r in RIVERS.items()}; lowres = (X, Y, U, V, N, CELL)
N = NF; CELL = 2 * HALF / (N - 1); xs = np.linspace(-HALF, HALF, N, dtype=np.float32); X, Y = np.meshgrid(xs, -xs)
dXc, dYc = X - CX, Y - CY; U = dXc * math.sin(ANG) + dYc * math.cos(ANG); V = dXc * math.cos(ANG) - dYc * math.sin(ANG)
H = HN; gy, gx = np.gradient(H, CELL); sl = np.hypot(gx, gy)
fine = fbm(3.2, 3.2, 4, 101, uu=U, vv=V) - .5
H = H + fine * np.where(H > .8, .12 + .9 * ss(.25, .8, sl), .05)
WATER = np.full((N, N), -99., np.float32)
for k, r in RIVERS.items():
    d, s = polyline_field(r["xy"]); w = (r["w"][0] + (r["w"][1] - r["w"][0]) * s) * (1 + .25 * np.sin(s * 90))
    bed = np.interp(s, r["t"], r["bed"])
    if k == "main": d = np.where(s > .805, 99, d)
    if k == "main": bed = np.where((s > T_APEX) & (fanN < 20), np.minimum(bed, fanN - .7), bed)
    bed = ndi.gaussian_filter(bed, 4)
    target = np.where(d < w, bed - .55 * (1 - (d / w) ** 2), bed + np.minimum((d - w) * .42, .55 + (d - w) * .12) + .18 * np.clip(d - w - 2, 0, None) ** 2)
    H = np.where(d < w + 9, np.minimum(H, target), H)
    WATER = np.where(d < w * 1.5 + .4, np.maximum(WATER, bed + .16), WATER)
# ---------- 三角洲：分流一再分岔 → 分流之間堆出灘地 → 灘地上自己長出樹枝狀潮溝 ----------
DT = .80; MOUTH = at(rm, DT); q0 = at(rm, DT + .05) - MOUTH; mang = math.atan2(to_xy(66, -130)[1] - MOUTH[1], to_xy(66, -130)[0] - MOUTH[0])
r_ = np.random.default_rng(12); DISTRIB = []; dq = np.full((N, N), 99.); dw = np.full((N, N), 99.)
def branch(p, a, L, w, lev):                                   # 每一段微彎，末端分成兩條，越分越窄
    global dq, dw
    k = np.linspace(0, 1, 26); bend = r_.uniform(-.32, .32); ang = a + bend * np.sin(k * math.pi) + .14 * np.sin(k * 9 + r_.uniform(0, 6)); st = L / 25
    pts = np.vstack([p, p + np.cumsum(np.stack([np.cos(ang), np.sin(ang)], 1) * st, 0)[:-1]]); DISTRIB.append(pts)
    d, t = polyline_field(pts); ww = w * (1 - .3 * t) * (1 + .22 * np.sin(t * 11 + lev)); dq = np.minimum(dq, d / ww); dw = np.minimum(dw, d - ww)
    if lev < 3:
        sp = r_.uniform(.27, .42); k2 = r_.uniform(.5, .72)
        for sgn, f in ((1, k2), (-1, 1.15 - k2)): branch(pts[-1], a * .55 + ang[-1] * .45 + sgn * sp * (1.5 if lev == 0 else 1), (L * r_.uniform(.85, 1.15) if lev < 2 else 34), w * .92 * f ** .5, lev + 1)
branch(MOUTH, mang, 13, 1.35, 0)
mx, my = X - MOUTH[0], Y - MOUTH[1]; mr = np.hypot(mx, my); ma = np.angle(np.exp(1j * (np.arctan2(my, mx) - mang)))
na, nb, nc = fbm(15, 15, 4, 201, uu=U, vv=V) - .5, fbm(5.5, 5.5, 4, 211, uu=U, vv=V) - .5, fbm(1.7, 1.7, 3, 221, uu=U, vv=V) - .5
reach = 57 * (1 - .36 * np.abs(ma / 1.35) ** 2.2) + 11 * np.exp(-(dw / 2.6) ** 2) * ss(1.5, .9, np.abs(ma)) - 5      # 沿分流伸得比較遠，分流之間是內凹的海灣
edge = reach - mr + 24 * na * ss(8, 30, mr) + 26 * nb * ss(24, 46, mr) + 15 * nc * ss(32, 52, mr)                                         # 越往外越破碎，最外側碎成小沙洲
zone = np.abs(ma) < 1.75
isle = zone & (edge > 0) & (mr > 3); cdN = up(cd, 1)
c0 = [int((MOUTH[0] + math.cos(mang) * 28 + HALF) / CELL), int((HALF - MOUTH[1] - math.sin(mang) * 28) / CELL)]; M_ = 270
j0, i0_ = max(0, c0[1] - M_), max(0, c0[0] - M_); win = (slice(j0, j0 + 2 * M_), slice(i0_, i0_ + 2 * M_))
mud = isle & (dw > 0) & ((cdN < 9) | (mr > 14))
def creeks(m, cell):                                           # 用同一個河流下切程式，讓退潮水流刻出潮溝；回傳匯流面積
    n = m.shape[0]; rr = np.random.default_rng(3); z = np.where(m, .4 + .25 * ndi.gaussian_filter(rr.random((n, n)), 2.5) * 4 + .08 * rr.random((n, n)), 0).astype(np.float32)
    z.tofile("/tmp/cz.f32"); np.full((n, n), .004, np.float32).tofile("/tmp/cu.f32"); (np.full((n, n), .05, np.float32) * (.6 + .8 * rr.random((n, n)))).astype(np.float32).tofile("/tmp/ck.f32"); (~m).astype(np.uint8).tofile("/tmp/cf.u8")
    subprocess.check_call(["/tmp/uplift", "/tmp/cz.f32", "/tmp/cu.f32", "/tmp/ck.f32", "/tmp/cf.u8", "/tmp/co.f32", str(n), str(cell), "60", "9", ".02", "/tmp/ca.f32"]); return np.where(m, np.fromfile("/tmp/ca.f32", np.float32).reshape(n, n), 0)
A_ = creeks(mud[win], CELL); cw = np.zeros((N, N), np.float32); lin = A_ > 2.2
d_, (jj_, ii_) = ndi.distance_transform_edt(~lin, return_indices=True); wd = np.clip(.10 + .055 * np.sqrt(A_[jj_, ii_]), 0, .62); cw[win] = np.where(mud[win], ss(1.0, .35, d_ * CELL / np.maximum(wd, .05)), 0)
top = .30 + .62 * ss(0, 5.5, edge) + .22 * ss(2.2, .4, dw) + .25 * nb                                                    # 分流兩側有天然堤，中間略低
off = np.where(edge > 0, 0, edge)
delta = np.where(edge > 0, top * ss(0, 1.3, edge) - .12 * ss(1.3, 0, edge), np.maximum(-.16 + .055 * off - .004 * off ** 2, -14))
blend = ss(1.75, 1.35, np.abs(ma)) * ss(2, 7, mr) * np.where(cdN < 10, 1, ss(20, 10, cdN))
H = np.where((cdN < 20) & (blend > 0), np.where(cdN > 2, H * (1 - blend * ss(0, 3, edge)) + np.maximum(delta, .25) * blend * ss(0, 3, edge), np.maximum(H, delta * blend + H * (1 - blend))), H)
H = np.where(mud, H - cw * (H + .38) * .96, H)
H = np.where((dw < 3) & (mr < 74), np.minimum(H, np.where(dw < 0, -.25 - .55 * np.clip(-dw, 0, 1), -.25 + .62 * dw + .10 * dw ** 2)), H)
MARSH = ss(.3, 2.2, edge) * isle * ss(17, 11, cdN + 30 * na + 12 * nb) * ss(-.02, .25, H)

# 牛軛湖：截彎取直留下的舊河道
OX = to_xy(70, -76); a0 = math.atan2(to_xy(60, -68)[1] - OX[1], to_xy(60, -68)[0] - OX[0])
q = np.linspace(a0 + .75, a0 + 2 * math.pi - .75, 60); oxp = np.stack([OX[0] + 5.6 * np.cos(q), OX[1] + 4.6 * np.sin(q)], 1)
do, so_ = polyline_field(oxp); wo = 1.15 * np.sin(np.clip(so_, .02, .98) * np.pi) ** .5; lev = float(np.median(H[do < 2])) - .35
H = np.where(do < wo + 3, np.minimum(H, np.where(do < wo, lev - .6 * (1 - (do / wo) ** 2), lev + .35 * (do - wo))), H); WATER = np.where(do < wo + .5, np.maximum(WATER, lev - .08), WATER)
WATER = np.where((WATER < .07) | ((mr < 75) & (up(rm['s'], 1) > DT) & (up(rm['d'], 1) < 12)), -99, WATER)

# ---------- 水壩與水庫 ----------
rb = RIVERS["basin"]; T_DAM = .235; DAM = at(rb, T_DAM); i0 = int(np.searchsorted(rb["cum"], T_DAM)); FL = rb["xy"][i0 + 4] - rb["xy"][i0 - 4]; FL /= np.linalg.norm(FL)
DAM_BED = float(np.interp(T_DAM, rb["t"], rb["bed"])); LEVEL = DAM_BED + 5.2
along = (X - DAM[0]) * FL[0] + (Y - DAM[1]) * FL[1]; lab, _ = ndi.label((H < LEVEL) & (along < 0) & (np.hypot(X - DAM[0], Y - DAM[1]) < 60))
sp = at(rb, T_DAM * .8); RES = lab == lab[int(round((HALF - sp[1]) / CELL)), int(round((sp[0] + HALF) / CELL))]
WATER = np.where(ndi.binary_dilation(RES, iterations=3) & (along < .3), LEVEL, WATER)
print("reservoir area", round(float(RES.sum() * CELL ** 2)), "level", round(LEVEL, 1), "touches crest?", bool((RES & (np.hypot(X - DAM[0], Y - DAM[1]) > 57)).any()))

H = H.astype(np.float32); H.tofile(os.path.join(OUT, "height.f32")); np.save(os.path.join(OUT, "height.npy"), H); WATER.astype(np.float32).tofile(os.path.join(OUT, "water.f32"))
def pl(a, k=1): return [[round(float(p[0]), 2), round(float(p[1]), 2)] for p in a[::k]]
pt = lambda u, v: [round(c, 2) for c in to_xy(u, v)]; P2 = lambda p: [round(float(p[0]), 2), round(float(p[1]), 2)]
sm = ndi.gaussian_filter(H, 3); gy, gx = np.gradient(sm, CELL); gs = np.degrees(np.arctan(np.hypot(gx, gy))); wet = ndi.distance_transform_edt(~((WATER > H) | (H < .25))) * CELL
bdN = up(bd, 1); dDel = np.hypot(X - at(rm, .66)[0], Y - at(rm, .66)[1])
city = np.clip(1.35 - bdN / (BR * 1.0), 0, 1) * (wet > 1.1) * (gs < 13)
port = np.clip(1.3 - dDel / 17, 0, 1) * (wet > 1.1) * (gs < 9)
fanm = (fanN < 20) & (up(fd, 1) < 36); farm = np.maximum(ss(11, 6, gs), fanm * ss(24, 15, gs)); terr = (up(oe, 1) > .5) & (up(rt['d'], 1) > 2.6) & (np.degrees(np.arctan(np.hypot(*np.gradient(ndi.gaussian_filter(H, 1.2), CELL)))) < 13); farm = np.maximum(farm, terr) * (H > .7) * (H < 13) * (wet > 1.0) * (city < .12) * (port < .12) * ss(3.5, 6, up(cd, 1)) * (1 - MARSH * (mr > 12))
port = port * (1 - MARSH * (mr > 10)); np.stack([farm, np.maximum(city, port), ss(.0, 2.5, H - .9) * ss(.35, .8, wet), MARSH], 0).astype(np.float32).tofile(os.path.join(OUT, "masks.f32"))
meta = {"half": HALF, "n": N, "rivers": {k: {"xy": pl(r["xy"], 4), "w": r["w"]} for k, r in RIVERS.items()}, "distributaries": [pl(p) for p in DISTRIB],
        "dam": {"xy": P2(DAM), "dir": P2(FL), "bed": DAM_BED, "level": LEVEL},
        "points": {"crest": pt(52, 40), "gorge": pt(30, 14), "fan": P2(APEX + ax2 * 14), "oxbow": P2(OX), "delta": P2(MOUTH), "basin": P2(BASIN_C), "port": P2(at(rm, .66)), "lagoon": P2(LAGC), "terraces": P2(TC),
                   "marineTerrace": pt(0, 68), "riceTerrace": pt(-10, 8), "tea": pt(-40, 2), "reservoir": P2(at(rb, .12))}}
json.dump(meta, open(os.path.join(OUT, "water.json"), "w"), ensure_ascii=False)
gy, gx = np.gradient(H, CELL); g = np.degrees(np.arctan(np.hypot(gx, gy))); L_ = H > .5
print("height", round(float(H.min()), 1), round(float(H.max()), 1), "slope>30/45/60 %", [round(float((g[L_] > t).mean() * 100), 1) for t in (30, 45, 60)])
