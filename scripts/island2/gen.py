"""新家鄉島地形產生器（第二版）。

座標：x 向東、y 向北，範圍 -HALF..HALF；高度單位與網頁相同（海平面 0）。
步驟：手畫海岸 → 褶皺山脈（異向脊狀雜訊）→ 預先刻出設計好的河谷 → C 水力侵蝕 → 蓋上設計地形（盆地、沖積扇、
曲流與牛軛湖、三角洲、台地與河階、潟湖沙洲、海階、火山離島）→ 最後刻河道。
輸出 out/height.npy（列 0 = 最北）、out/water.json（河流、水壩、地標）。
用法：python3 gen.py [--n 1024] [--drops 400000]
"""
import json, math, os, subprocess, sys
import numpy as np
from scipy import ndimage as ndi
from PIL import Image, ImageDraw

def arg(k, d): return type(d)(sys.argv[sys.argv.index(k) + 1]) if k in sys.argv else d
HALF = 200.0
N = arg("--n", 1024)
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

# ---------- 山脈 ----------
CREST = [(162, 18), (128, 30), (90, 36), (52, 40), (10, 42), (-34, 40), (-80, 34), (-124, 22), (-160, 8)]
crest_xy = np.array([to_xy(u, v) for u, v in chaikin(CREST, 3, closed=False)])
dcr, scr = polyline_field(crest_xy)
side_east = V > np.interp(U, [c[0] for c in CREST][::-1], [c[1] for c in CREST][::-1])
sig = np.where(side_east, 20.0, 40.0)
env = np.exp(-(dcr / sig) ** 1.7) * ss(0.0, 0.18, scr) * ss(1.0, 0.85, scr)
# 褶皺：沿著山軸拉長的脊狀雜訊 → 一條條平行的山脊與縱谷
folds = ridged(90, 24, 4, 31)
massive = fbm(40, 18, 3, 41)
mount = 42 * env * (0.55 + 0.45 * folds) * (0.8 + 0.4 * massive)
foot = 6 * np.exp(-(dcr / 62) ** 2) * (0.5 + ridged(50, 24, 3, 51))      # 山前丘陵
plain = 1.0 + 4.5 * ss(0, 70, cd) + 1.6 * fbm(30, 30, 3, 61)
H = plain + np.maximum(mount, foot * (1 - env))
H = np.where(LAND, H * ss(0, 3.5, cd) + 0.3, -2 - 16 * ss(0, 50, -cd) + 1.5 * n2)

# ---------- 設計的河流（u, v 控制點） ----------
RIVERS = {
    "main":    dict(uv=[(34, 40), (36, 28), (30, 14), (26, 0), (24, -12), (22, -26), (28, -38), (38, -44), (34, -54), (44, -62),
                        (56, -58), (60, -68), (52, -76), (60, -86), (66, -98), (68, -112)], w=(0.8, 3.0)),
    "basin":   dict(uv=[(104, 34), (104, 22), (110, 10), (116, -2), (120, -14), (128, -24), (142, -34), (154, -44), (160, -58)], w=(0.7, 2.2)),
    "terrace": dict(uv=[(-56, 38), (-60, 24), (-58, 10), (-66, -4), (-62, -18), (-72, -30), (-68, -44), (-78, -58), (-80, -72), (-86, -90)], w=(0.7, 2.2)),
    "lagoon":  dict(uv=[(-114, -14), (-118, -34), (-122, -52), (-126, -70)], w=(0.5, 1.2)),
    "east1":   dict(uv=[(70, 46), (76, 58), (80, 72)], w=(0.4, 0.9)),
    "east2":   dict(uv=[(-90, 42), (-92, 54), (-94, 66)], w=(0.4, 0.9)),
}
for r in RIVERS.values():
    r["xy"] = np.array([to_xy(u, v) for u, v in chaikin(r["uv"], 4, closed=False)])
    r["d"], r["s"] = polyline_field(r["xy"])

# 預先刻河谷：讓侵蝕沿著設計的路線長出主流
for r in RIVERS.values():
    H = np.where(LAND, H - 7 * np.exp(-(r["d"] / 6) ** 2) * ss(4, 16, H), H)

# ---------- 侵蝕 ----------
mask = (LAND & (H > 0.5)).astype(np.float32) * ss(0.5, 3, H)
H.astype(np.float32).tofile("/tmp/h_in.f32"); mask.astype(np.float32).tofile("/tmp/m_in.f32")
exe = "/tmp/erode"
if not os.path.exists(exe): subprocess.check_call(["gcc", "-O3", "-march=native", "-ffast-math", "-o", exe, os.path.join(HERE, "erode.c"), "-lm"])
subprocess.check_call([exe, "/tmp/h_in.f32", "/tmp/h_out.f32", str(N), str(DROPS), "3", "/tmp/m_in.f32"])
H = np.fromfile("/tmp/h_out.f32", np.float32).reshape(N, N)
# 崩積：超過安息角（約 38°）的坡，把土石往低處送，消掉侵蝕留下的刀刃狀溝壁
def thermal(H, deg, it, m):
    tal = math.tan(math.radians(deg)) * CELL
    for _ in range(it):
        D = np.zeros_like(H)
        for dy, dx, dd in ((0, 1, 1), (1, 0, 1), (1, 1, 1.414), (1, -1, 1.414)):
            nb = np.roll(np.roll(H, -dy, 0), -dx, 1); diff = H - nb
            ex = (np.abs(diff) - tal * dd) * 0.12; ex = np.clip(ex, 0, None) * np.sign(diff) * m
            D -= ex; D += np.roll(np.roll(ex, dy, 0), dx, 1)
        H = H + D
    return H
H = thermal(H, 38, 50, mask)
H = np.where(LAND, ndi.gaussian_filter(H, 0.6), H)

# ---------- 盆地（北部，西側有丘陵隔開海岸平原） ----------
BASIN_C = to_xy(124, -14)
bang = np.arctan2(Y - BASIN_C[1], X - BASIN_C[0])
bd = np.hypot(X - BASIN_C[0], (Y - BASIN_C[1])) / (1 + 0.16 * np.sin(2 * bang + 0.7) + 0.08 * np.sin(3 * bang + 2.1))
bnoise = 3.0 * n2
BR = 21
rimband = np.exp(-((bd - BR - 7 + bnoise) / 6) ** 2)
rimh = (6 + 6 * fbm(12, 12, 3, 71)) * (0.6 + 0.4 * ss(-1, 1, np.cos(bang - math.radians(20))))
floor = 3.4 + 1.4 * ss(BR * 0.5, BR, bd) + 0.4 * n3
blend = ss(BR - 3, BR + 5, bd + bnoise)
H = np.where(bd + bnoise < BR + 5, floor * (1 - blend) + np.maximum(H, floor + rimh * rimband) * blend, np.maximum(H, H * (1 - rimband) + rimh * rimband))

# ---------- 台地（河階河中段兩岸：不規則的高平台，邊緣被小溪切成齒狀） ----------
rt = RIVERS["terrace"]
TC = to_xy(-66, -30)
pd = np.hypot(X - TC[0], (Y - TC[1]) * 1.25)
pang = np.arctan2(Y - TC[1], X - TC[0])
prad = 30 * (1 + 0.22 * np.sin(3 * pang + 0.4) + 0.12 * np.sin(5 * pang + 2.0)) + 7 * n2 + 5 * (ridged(8, 8, 3, 91) - 0.5)
pedge = ss(prad, prad - 7, pd)
ptop = 11.5 + 2.0 * n1 * 2 + 0.7 * n3 - 0.06 * (pd)
H = np.where(LAND & (pedge > 0), np.maximum(H, ptop * pedge + H * (1 - pedge)), H)

# ---------- 東岸海階（中段，兩層階面＋階崖） ----------
ED = sdf(land) + 1.6 * n2 + 5 * n1
fade = ss(70, 45, np.abs(U - 5 + 12 * n1)) * (V > 30)
prof = np.interp(ED, [0, 0.8, 4.2, 5.2, 8.6, 9.8, 14, 22], [0.4, 2.6, 3.0, 6.4, 7.0, 9.5, 14, 22])
H = np.where((fade > 0) & (ED > 0) & (ED < 22), H * (1 - fade) + np.minimum(np.maximum(prof + 0.25 * n3, np.minimum(H, prof)), np.maximum(H, prof) * 0 + prof + np.clip(H - prof, 0, None) * ss(12, 22, ED)) * fade, H)

# ---------- 火山離島與珊瑚礁 ----------
ISLET = to_xy(-122, 128)
idist = np.hypot(X - ISLET[0], Y - ISLET[1]) * (1 + 0.06 * n2)
cone = 30 * np.exp(-(idist / 12) ** 1.5) - 8 * np.exp(-(idist / 3.0) ** 2) + 2.2 * ss(14, 6, idist) * n3
reef = -0.35 * ss(20, 18, idist) * ss(14, 17, idist)
H = np.where(idist < 30, np.maximum(H, np.where(idist < 16.5, cone, np.maximum(reef - 0.1, -3 - (idist - 18) * 1.6))), H)

# ---------- 刻河道（河床沿河往下游單調下降）：先刻一次決定河床，所有地形都蓋好後再刻一次，讓河岸變成緩坡 ----------
def carve(H, rivers):
    H_pre = H.copy()
    for name, r in rivers.items():
        xy = r["xy"]; sx = ((xy[:, 0] + HALF) / CELL).clip(0, N - 1); sy = ((HALF - xy[:, 1]) / CELL).clip(0, N - 1)
        raw = ndi.map_coordinates(H_pre, [sy, sx], order=1)
        seg = np.r_[0, np.cumsum(np.hypot(*np.diff(xy, axis=0).T))]; s = seg / seg[-1]
        bed = np.minimum.accumulate(ndi.uniform_filter1d(raw, 9) - 0.6)
        bed = np.minimum(bed, -0.7 + (bed + 0.7) * ss(1.0, 0.9, s))
        r["bed"], r["sl"] = bed, s
        bedg = np.interp(r["s"], s, bed)
        w = r["w"][0] + (r["w"][1] - r["w"][0]) * r["s"]
        bank = bedg + 0.6 + 0.22 * np.clip(r["d"] - w, 0, None) ** 1.3
        channel = bedg - 0.55 * (1 - (r["d"] / np.maximum(w, 1e-3)) ** 2)
        target = np.where(r["d"] < w, channel, bank)
        wgt = 1 - ss(w + 2, w * 3 + 14, r["d"])
        H = np.minimum(H, H * (1 - wgt) + np.minimum(H, target) * wgt)
    return H
H = carve(H, RIVERS)

# ---------- 沖積扇（主河出山口） ----------
rm = RIVERS["main"]
apex_i = int(len(rm["xy"]) * 0.36); APEX = rm["xy"][apex_i]
fd = np.hypot(X - APEX[0], Y - APEX[1])
dirv = rm["xy"][apex_i + 60] - APEX; dirv = dirv / np.linalg.norm(dirv)
cosa = ((X - APEX[0]) * dirv[0] + (Y - APEX[1]) * dirv[1]) / np.maximum(fd, 1e-3)
FR = 30.0
apex_h = float(np.interp(0.36, rm["sl"], rm["bed"])) + 1.5
fan = (apex_h * np.clip(1 - fd / FR, 0, 1) ** 1.25 + 1.2) * ss(-0.35, 0.45, cosa)
fan = np.where(rm["d"] < 1.2, fan - 0.9, fan)
H = np.where((fd < FR) & LAND, np.maximum(H, fan), H)

# ---------- 牛軛湖（主河旁邊，舊河道彎） ----------
OX = to_xy(48, -50)
od = np.hypot(X - OX[0], Y - OX[1]); oa = np.arctan2(Y - OX[1], X - OX[0])
cres = (np.abs(od - 5.5) < 1.0) & (np.cos(oa - math.radians(150)) > -0.4)
H = np.where(cres, np.minimum(H, -0.5), H)

# ---------- 三角洲 ----------
mouth_i = int(len(rm["xy"]) * 0.9); MOUTH = rm["xy"][mouth_i]
md = rm["xy"][-1] - MOUTH; mang = math.atan2(md[1], md[0])
dd = np.hypot(X - MOUTH[0], Y - MOUTH[1])
lobes = np.zeros_like(H); DISTRIB = []
for off, L in [(-0.8, 20), (-0.25, 24), (0.35, 22), (0.9, 17)]:
    a = mang + off; ex, ey = MOUTH[0] + math.cos(a) * L, MOUTH[1] + math.sin(a) * L
    pts = np.array([(MOUTH[0] * (1 - t) + ex * t + 1.8 * math.sin(t * 7 + off * 3) * -math.sin(a), MOUTH[1] * (1 - t) + ey * t + 1.8 * math.sin(t * 7 + off * 3) * math.cos(a)) for t in np.linspace(0, 1, 30)])
    DISTRIB.append(pts)
    dl, sl = polyline_field(pts)
    lobes = np.maximum(lobes, (1.5 - 1.3 * sl) * np.exp(-(dl / (4 + 6 * sl)) ** 2))
    H = np.where((dl < 0.8 + 0.6 * sl) & (dd < 32), np.minimum(H, -0.5), H)
H = np.where((dd < 34) & (H < 1.6) & (lobes > 0.05), np.maximum(H, lobes - 0.3 + 0.25 * n3), H)
for pts in DISTRIB:
    dl, sl = polyline_field(pts)
    H = np.where((dl < 0.8 + 0.6 * sl), np.minimum(H, -0.5), H)

# ---------- 河階（台地上被河流切出三層階面） ----------
tb = pedge > 0.2
bedt = np.interp(rt["s"], rt["sl"], rt["bed"])
edge_n = 1.5 * n2
for (d0, d1, rise) in [(3.2, 9.0, 1.4), (9.0, 15.5, 3.6), (15.5, 23.0, 6.6)]:
    m = tb & (rt["d"] + edge_n > d0) & (rt["d"] + edge_n < d1) & (H > bedt + rise)
    H = np.where(m, bedt + rise + 1.0 + 0.15 * n3, H)

# ---------- 潟湖與沙洲（西南：靠海岸距離決定） ----------
LAGC = to_xy(-128, -80)
ld = np.hypot(X - LAGC[0], Y - LAGC[1])
lzone = ss(30, 22, ld + 4 * n2)
cdl = cd + 0.8 * n2
lagoon = (lzone > 0.5) & (cdl > -0.5) & (cdl < 6.5)
H = np.where(lagoon, np.minimum(H, -0.6 + 0.2 * n3), H)
bar = (lzone > 0.35) & (cdl > -4.2) & (cdl < -2.2)
inlet = np.hypot(X - to_xy(-114, -84)[0], Y - to_xy(-114, -84)[1]) < 2.2
H = np.where(bar & ~inlet, np.maximum(H, 0.8 + 0.3 * n3), H)

H = carve(H, RIVERS)

# ---------- 水壩與水庫 ----------
rb = RIVERS["basin"]
segb = np.r_[0, np.cumsum(np.hypot(*np.diff(rb["xy"], axis=0).T))]; sb = segb / segb[-1]
di = int(np.searchsorted(sb, 0.2)); DAM = rb["xy"][di]
FL = rb["xy"][di + 3] - rb["xy"][di - 3]; FL = FL / np.linalg.norm(FL)
DAM_BED = float(np.interp(0.2, rb["sl"], rb["bed"])); DAM_LEVEL = DAM_BED + 6.5

# 水庫範圍：水壩上游、低於水位、和壩址相連的谷地
up = (rb["s"] > 0.03) & (rb["d"] < 20) & (((X - DAM[0]) * FL[0] + (Y - DAM[1]) * FL[1]) < -0.8)
lab, _ = ndi.label(up & (H < DAM_LEVEL))
seed_pt = rb["xy"][int(np.searchsorted(sb, 0.17))]
sl_ = lab[int(round((HALF - seed_pt[1]) / CELL)), int(round((seed_pt[0] + HALF) / CELL))]
RES = (lab == sl_) & (sl_ > 0)
Image.fromarray((RES * 255).astype(np.uint8)).save(os.path.join(OUT, "reservoir.png"))
print("reservoir cells", int(RES.sum()), "level", round(DAM_LEVEL, 2))
H = H.astype(np.float32); np.save(os.path.join(OUT, "height.npy"), H); H.tofile(os.path.join(OUT, "height.f32"))
def pl(a, k=1): return [[round(float(p[0]), 2), round(float(p[1]), 2)] for p in a[::k]]
pt = lambda u, v: [round(c, 2) for c in to_xy(u, v)]
meta = {"half": HALF, "n": N,
        "rivers": {k: {"xy": pl(r["xy"], 4), "bed": [round(float(b), 2) for b in np.interp(np.linspace(0, 1, len(r["xy"][::4])), r["sl"], r["bed"])], "w": r["w"]} for k, r in RIVERS.items()},
        "distributaries": [pl(p) for p in DISTRIB],
        "dam": {"xy": [float(DAM[0]), float(DAM[1])], "bed": DAM_BED, "level": DAM_LEVEL},
        "points": {"crest": pt(52, 40), "gorge": pt(28, 8), "fan": [float(APEX[0]), float(APEX[1])], "oxbow": [float(OX[0]), float(OX[1])],
                   "delta": [float(MOUTH[0]), float(MOUTH[1])], "basin": [float(BASIN_C[0]), float(BASIN_C[1])], "lagoon": [float(LAGC[0]), float(LAGC[1])],
                   "terraces": pt(-68, -32), "marineTerrace": pt(0, 66), "islet": [float(ISLET[0]), float(ISLET[1])],
                   "riceTerrace": pt(-12, 8), "tea": pt(-36, 4), "reservoir": [float(DAM[0]), float(DAM[1])]}}
json.dump(meta, open(os.path.join(OUT, "water.json"), "w"), ensure_ascii=False)
print("height", round(float(H.min()), 1), round(float(H.max()), 1), "land%", round(float((H > 0).mean() * 100), 1))
