"""火山島（和家鄉島差不多大的鄰島，用來教內營力）。

西北半邊：老火山，山頂塌陷成破火山口湖，外坡被河流切得很深，外圍有裙礁。
東南半邊：年輕的層狀火山，坡面平滑、山頂有火口；往東南一條裂隙上排著寄生火山錐，熔岩流進海裡造出新陸地。
東北：正斷層，一側抬升成斷層崖。
輸出 out/v_height.f32、v_masks.f32（農地、聚落、樹、熔岩、灰燼、地熱）、v_water.f32、v_meta.json、section.png（內部剖面貼圖）
"""
import json, math, os, subprocess
import numpy as np
from scipy import ndimage as ndi
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, "out")
K = 1.35                                                       # 輸出時等比放大（上面的設計尺寸不用動）
HALF, N, C0 = 100.0, 1024, (174.0, -62.0)                   # 區塊半寬、格數、中心在全域座標的位置
CELL = 2 * HALF / (N - 1); xs = np.linspace(-HALF, HALF, N, dtype=np.float32); X, Y = np.meshgrid(xs, -xs)
def ss(a, b, x): t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)
def noise(sc, seed, o=4):
    t, n, a = 0, 0, 1.
    for k in range(o):
        s = sc / 2 ** k; g = int(2 * HALF / s) + 4; q = np.random.default_rng(seed + k).random((g, g)).astype(np.float32)
        t = t + a * ndi.map_coordinates(q, [(Y + HALF) / s + .5, (X + HALF) / s + .5], order=3, mode="wrap"); n += a; a *= .5
    return t / n - .5
def smax(a, b, k): h = np.clip(.5 + .5 * (a - b) / k, 0, 1); return b * (1 - h) + a * h + k * h * (1 - h)
na, nb, nc = noise(48, 1), noise(15, 11), noise(4.5, 21)
OLD, YNG = np.array((-24., 20.)), np.array((17., -9.))
wx, wy = X + 26 * na + 9 * nb, Y + 26 * noise(48, 31) + 9 * noise(15, 41)
ro = np.hypot(wx - OLD[0], (wy - OLD[1]) * 1.08); ry = np.hypot(X - YNG[0] + 2 * na, Y - YNG[1] + 2 * nb); ay = np.arctan2(Y - YNG[1], X - YNG[0])

# ---------- 老火山：盾狀外形＋破火山口 ----------
RC = 10.5; zo = 20.5 * np.exp(-(np.clip(ro - RC, 0, None) / 24) ** 1.25) - 4.2
rc = np.hypot(X - OLD[0], Y - OLD[1]) * (1 + .12 * nb * 2 + .06 * np.sin(3 * np.arctan2(Y - OLD[1], X - OLD[0])))
LAKE = 7.6; cal = np.where(rc < RC, LAKE - 2.6 * ss(8.2, 4.5, rc) + 11 * ss(8.0, RC, rc) ** 1.3, 99)
# ---------- 侵蝕老火山：固定海岸與火口，讓放射狀河谷自己切出來 ----------
z = zo + .8 * nb + .3 * nc; fix = (z < .1) | (rc < RC - .6)
z0 = np.where(z < .1, .1, np.where(rc < RC, np.minimum(cal, 30), z)).astype(np.float32)
z0.tofile("/tmp/vz.f32"); np.full((N, N), .02, np.float32).tofile("/tmp/vu.f32"); (.055 * (1 + 1.2 * nb + 1.5 * nc)).clip(.01).astype(np.float32).tofile("/tmp/vk.f32"); fix.astype(np.uint8).tofile("/tmp/vf.u8")
subprocess.check_call(["/tmp/uplift", "/tmp/vz.f32", "/tmp/vu.f32", "/tmp/vk.f32", "/tmp/vf.u8", "/tmp/vo.f32", str(N), str(CELL), "26", "1.1", ".05"])
He = np.fromfile("/tmp/vo.f32", np.float32).reshape(N, N); He = np.where(fix, z0, He); Ho = np.where(z < .1, z, He)
Ho = np.where(rc < RC + 2, ndi.gaussian_filter(Ho, 1.5), Ho)
# ---------- 年輕火山：凹形坡（上陡下緩），幾乎沒有河谷 ----------
RK = 3.3; zy = 27 * np.exp(-np.clip(ry - RK, 0, None) / 21) - 5.4 + .35 * np.cos(ay * 23 + 9 * nb) * ss(4, 12, ry) * ss(34, 16, ry) + .5 * nb
zy = np.where(ry < RK, zy - 3.0 * np.clip(1 - (ry / RK) ** 2, 0, 1) ** .7, zy)
H = smax(Ho, zy, 2.4); young = ss(-1.5, 2.5, zy - Ho)
# ---------- 裂隙上的寄生火山錐 ----------
RD = np.array((math.cos(-.72), math.sin(-.72))); cones = []
for k, (t, off, r, h) in enumerate([(15, .8, 3.3, 3.6), (22.5, -1.2, 3.8, 4.2), (30, 1.0, 3.0, 3.1), (36.5, -.4, 2.5, 2.4)]):
    c = YNG + RD * t + np.array((-RD[1], RD[0])) * off; cones.append(c); d = np.hypot(X - c[0], Y - c[1]) * (1 + .1 * nb)
    p_ = np.clip(1 - np.clip(d - r * .28, 0, None) / (r * 1.25), 0, None); H = H + h * p_ ** 1.25 - np.where(d < r * .28, 1.3 * (1 - (d / (r * .28)) ** 2), 0)
# ---------- 熔岩流：一股一股疊出來 ----------
# 每一股由許多小舌瓣接成：順著當下的地形往低處走、帶一點慣性和隨機，鋪上去之後地形變高，下一股就會繞開 →
# 自然分岔、留下沒被淹沒的小塊樹林；碰到海水容易停住，反覆堆積成寬扇形的熔岩三角洲
lava, lavaold, LAGE = np.zeros((N, N)), np.zeros((N, N)), np.zeros((N, N)); rl = np.random.default_rng(21)
def flow(vent, n, mask, rad, th, seadie, spread):
    global H
    x, y = vent + rl.normal(0, .9, 2); ang = None; sea_ = 0; th0 = th
    for k in range(n):
        i, j = (x + HALF) / CELL, (HALF - y) / CELL; q = 7
        if not (40 < i < N - 40 and 40 < j < N - 40): return
        th = th0 * min(1, .12 + k / 14); i0, j0 = int(i), int(j); w = H[j0 - q:j0 + q + 1, i0 - q:i0 + q + 1]; gx = (w[:, -3:].mean() - w[:, :3].mean()); gy = (w[:3].mean() - w[-3:].mean()); g = math.hypot(gx, gy); dn = math.atan2(-gy, -gx)
        wet_ = H[j0, i0] < .15; s_ = min(1, g / 1.6) * (.45 if wet_ else 1)
        a = dn + rl.normal(0, .35 + spread * (1 - s_)) ; ang = a if ang is None else math.atan2(math.sin(ang) * .45 + math.sin(a) * .55, math.cos(ang) * .45 + math.cos(a) * .55)
        r1 = rad * rl.uniform(.75, 1.3) * (1.25 - .45 * s_) * (1.55 if wet_ else 1); r2 = r1 * (.95 if wet_ else .55 + .3 * (1 - s_)); R = int(r1 * 1.3 / CELL) + 2
        sl = (slice(j0 - R, j0 + R + 1), slice(i0 - R, i0 + R + 1)); dx, dy = X[sl] - x, Y[sl] - y; u, v = dx * math.cos(ang) + dy * math.sin(ang), -dx * math.sin(ang) + dy * math.cos(ang)
        e = np.sqrt((u / r1) ** 2 + (v / r2) ** 2) * (1 + .55 * nc[sl] + .5 * nb[sl]); m = ss(1.0, .55, e); h0 = H[sl]; floor_ = np.where(h0 < .1, np.maximum(h0, .05 + .18 * m), h0)
        H[sl] = h0 * (1 - m) + (floor_ + th * (.6 + .4 * s_) * m) * m if not wet_ else np.maximum(h0, (.15 + th * .55) * m + h0 * (1 - m)); mask[sl] = np.maximum(mask[sl], m)
        st = r1 * (.38 if wet_ else .62); x += math.cos(ang) * st; y += math.sin(ang) * st
        sea_ += wet_
        if sea_ > 7 or (wet_ and rl.random() < seadie * .5): return
V1, V2 = cones[1] + RD * 1.0, cones[2] + RD * .6; VS = YNG + np.array((3.6, 2.6))
for _ in range(13): flow(cones[0] + (1.0, -2.2), 90, lavaold, 1.6, .10, .45, .6)                                     # 幾百年前的舊熔岩：已經風化、長出植物
for _ in range(9): flow(VS, 70, lavaold, 1.2, .08, .45, .6)
for _ in range(17): flow(V1, 110, lava, 1.45, .10, .42, .55)                                                          # 最近一次噴發
for _ in range(8): flow(V2, 90, lava, 1.25, .09, .42, .55)
# 入海處：相鄰的舌瓣會併成一片，把細縫填滿、把太細的手指磨掉 → 寬扇形
disk = lambda r: np.hypot(*np.mgrid[-int(r / CELL):int(r / CELL) + 1, -int(r / CELL):int(r / CELL) + 1]) <= r / CELL
def dil(m, r): return ndi.distance_transform_edt(~m) * CELL <= r
def ero(m, r): return ndi.distance_transform_edt(m) * CELL > r
solid = (H > .12) | (lava > .4) | (lavaold > .4); sh_ = ero(dil(solid, 3.4 + 2.2 * nb + 1.2 * nc), 3.4); sh_ = dil(ero(sh_, 1.7), 1.7 + .8 * nc); new_ = sh_ & ~solid & (ndi.gaussian_filter(np.maximum(lava, lavaold), 9) > .22); gone = solid & ~sh_ & (H < 1.6) & ((lava > .1) | (lavaold > .1))
for m in (new_ & (ndi.gaussian_filter(lava, 9) >= ndi.gaussian_filter(lavaold, 9)),): lava = np.where(m, 1, lava); lavaold = np.where(new_ & ~m, 1, lavaold)
H = np.where(gone, -.8, H); lava = np.where(gone, 0, lava); lavaold = np.where(gone, 0, lavaold); H = np.where(new_, .42 + .5 * nb, H); H = np.where(ndi.binary_dilation(new_ | gone, iterations=4), ndi.gaussian_filter(H, 2.2), H)
lava = np.where(ndi.binary_dilation(lava > .3, iterations=3) & (H < 2.2), 1, lava)
lava, lavaold = ss(.25, .6, lava), ss(.25, .6, lavaold) ; lavaold *= 1 - lava
tex = np.abs(noise(2.6, 61, 3)) * 1.1 + .5 * np.abs(noise(.9, 71, 2)); H = H + (lava * .85 + lavaold * .4) * tex * ss(-.3, .5, H)          # 表面的繩狀皺摺與碎塊
anyl = np.maximum(lava, lavaold)

# ---------- 正斷層：東北側下降 ----------
fa = (X - 8) * .55 + (Y - 30) * .835 + 2.5 * na; ext = ss(-26, -14, X) * ss(52, 34, X) * ss(4, 12, H + 6 * ss(0, 4, H)) ; H = H + np.where(H > -3, (4.6 * ss(.5, -.3, fa) * ss(-26, -4, fa) - .6 * ss(0, .6, fa) * ss(20, 6, fa)) * ext, 0)
# ---------- 海岸：老的一側有裙礁，新熔岩海岸沒有（珊瑚還來不及長） ----------
land = H > 0; cd = (ndi.distance_transform_edt(land) - ndi.distance_transform_edt(~land)) * CELL
newc = ndi.gaussian_filter(np.maximum(anyl, young), 9); reefw = 5.2 * ss(.62, .25, newc) * (1 + 1.4 * nb); o = -cd
sea = np.where(o < reefw, -.55 - .25 * np.sin(np.clip(o / np.maximum(reefw, .1), 0, 1) * math.pi) + .42 * ss(reefw - 1.3, reefw - .4, o) + .15 * nc, -.6 - .62 * (o - np.clip(reefw, 0, None)))
H = np.where(land, H, np.maximum(np.where(reefw < .6, np.maximum(H, -.7 * o - .1), sea), -17.5)); H = np.where((o > 0) & (o < 1), H * o + (-.25 * o) * (1 - o), H)
old = 1 - ss(.15, .5, np.maximum(young * .8, anyl)); be = old * ss(4, 1, ndi.gaussian_filter(np.clip(H, 0, 30), 6)); H = np.where(land & (cd < 3) & (anyl < .2), H * (1 - be) + np.minimum(H, .33 * cd) * be, H)
WATER = np.where((rc < RC) & (H < LAKE), LAKE, -99)
gy, gx = np.gradient(ndi.gaussian_filter(H, 2), CELL); g = np.degrees(np.arctan(np.hypot(gx, gy)))
ash = young * ss(11, 16, H + 5 * nb) ; geo = np.exp(-(np.hypot(X - 2, Y + 24) / 2.9) ** 2) * (nb + nc > -.12)           # 地熱谷
farm = ss(21, 13, g) * (H > .9) * (H < 9) * (anyl < .05) * (cd > 3) * ss(.1, -.05, na * 0 - .2) * (geo < .15); town = np.maximum(np.exp(-(np.hypot(X + 52, Y - 2) / 7.5) ** 2), .0) * (g < 24) * (cd > 1.5)
farm = farm * (town < .15); bare = ss(.5, 1.6, H) * (1 - ss(.02, .2, lava)) * (1 - .8 * ss(.1, .5, lavaold)) * (1 - ss(.25, .8, ash)) * (1 - ss(.1, .3, geo)) * (WATER < 0)
np.stack([farm, town * 1.3, bare, lava, ash, geo, lavaold]).astype(np.float32).tofile(os.path.join(OUT, "v_masks.f32")); (H * K).astype(np.float32).tofile(os.path.join(OUT, "v_height.f32")); np.where(WATER > 0, WATER * K, -99).astype(np.float32).tofile(os.path.join(OUT, "v_water.f32"))

# ---------- 內部剖面：切面通過破火山口與年輕火山 ----------
dv = (YNG - OLD) / np.linalg.norm(YNG - OLD); nv = np.array((-dv[1], dv[0])); MID = (YNG + OLD) / 2; S0, S1, ZB = -88., 88., -46.
W_, HH = 3520, 1700; s = np.linspace(S0, S1, W_); px = (MID[0] + dv[0] * s + HALF) / CELL; py = (HALF - MID[1] - dv[1] * s) / CELL
top = ndi.map_coordinates(H, [py, px], order=1, mode="nearest"); z = np.linspace(40, ZB, HH); S, Z = np.meshgrid(s, z); so, sy = np.dot(OLD - MID, dv), np.dot(YNG - MID, dv)
rg = np.random.default_rng(4); nn = ndi.gaussian_filter(rg.standard_normal((HH, W_)), (6, 26)); nn /= nn.std(); nf = ndi.gaussian_filter(rg.standard_normal((HH, W_)), 1.6); nf /= nf.std(); nl = ndi.gaussian_filter(rg.standard_normal((HH, W_)), (30, 60)); nl /= nl.std()
T = np.broadcast_to(top, Z.shape); col = np.zeros((HH, W_, 3)); lin = lambda *c: np.array(c, float)
def put(m, c): col[:] = col * (1 - m[..., None]) + np.asarray(c) * m[..., None]
crust = (Z + 30 + 1.2 * nl); put(np.ones_like(Z), lin(.30, .27, .26)); put(ss(-15.5, -16, Z + .5 * nl), lin(.25, .235, .24)); put(ss(-.2, .2, np.sin((Z + .6 * nl) * 2.2)) * (Z < -17) * .25, lin(.36, .33, .31))      # 海洋地殼：玄武岩層
put(ss(.4, -.4, Z + 38 + 1.0 * nl), lin(.20, .25, .19))                                                                         # 下部：輝長岩、地函
co = T - Z; y_ = ss(-6, 6, S - (so + sy) / 2 - 5 - (Z * .35))                                                                    # 兩座火山體的交界
lay = lambda k, f: .5 + .5 * np.sin(k * f + .30 * nn)
inside = (Z > -16) * (co > 0)
Lo = lay(Z + .42 * np.abs(S - so) + .8 * nl, 1.9); put(inside * (1 - y_), lin(.44, .37, .31)); put(inside * (1 - y_) * ss(.35, .65, Lo) * .8, lin(.33, .28, .25))
rr = np.abs(S - sy); Ly = lay(Z + 40 - 27 * np.exp(-rr / 21) + .3 * nl, 2.6); put(inside * y_, lin(.60, .47, .33)); put(inside * y_ * ss(.42, .58, Ly), lin(.27, .22, .21))    # 層狀火山：熔岩與火山灰交替
put(inside * (np.abs(S - so) < 10.5 + .25 * (Z + 16)) * (Z < 5.2) * .55, lin(.40, .36, .36))                                   # 塌陷的岩塊
for sg in (-1, 1): put(ss(.38, .16, np.abs(S - so - sg * (10.8 + .06 * (Z - 9)))) * (Z < 12) * (Z > -24), lin(.12, .1, .1))      # 環狀斷層
def glow(d): put(ss(.9, .0, d), lin(.45, .12, .04)); put(ss(.15, -.25, d), lin(.95, .33, .05)); put(ss(-.5, -1.6, d), lin(1., .62, .18))
ch = lambda c, a, b, w: (np.sqrt(((S - c[0]) / a) ** 2 + ((Z - c[1]) / b) ** 2) - 1) * min(a, b) + w * nl
mg = ch((sy - 2, -24.5), 17, 5.6, .5); cond = np.abs(S - sy - .5 * np.sin(Z * .22)) - (.62 + .03 * np.clip(-Z, 0, 20)); cond = np.where((Z > 18.5) | (Z < -24), 9, cond)
deep = np.abs(S - sy + 3 - 2.0 * np.sin(Z * .13)) - 1.3; deep = np.where(Z > -27, 9, deep); sill = np.where((S > sy + 1) & (S < sy + 19), np.abs(Z + 7.5 + .1 * (S - sy) + .3 * nl) - .5, 9)
dk = [np.where((Z > -20) & (Z < zt), np.abs(S - (sy + a) - (Z + 20) * b - .25 * nl) - .26, 9) for a, b, zt in ((6, .30, 9.5), (-7, -.34, 5), (12, .28, 2))]
solid = ch((so + 1, -25), 12, 4.2, .5); put(ss(.5, -.2, solid), lin(.47, .40, .40)); put(ss(.5, -.2, solid) * ss(.3, 1.2, nf) * .6, lin(.62, .55, .54))                     # 老岩漿庫已經冷卻成侵入岩
glow(np.minimum.reduce([mg, cond, deep, sill] + dk)); col *= (1 + .07 * nf)[..., None]; col *= (.86 + .14 * ss(0, 1.2, co))[..., None]
from PIL import Image
Image.fromarray((np.clip(col, 0, 1) ** 1.35 * 255).astype(np.uint8)).save(os.path.join(OUT, "section.png"))
glo = lambda p: [round(float(p[0] * K + C0[0]), 2), round(float(p[1] * K + C0[1]), 2)]
json.dump({"k": K, "half": HALF * K, "n": N, "center": C0, "lake": LAKE * K, "section": {"mid": glo(MID), "dir": list(map(float, dv)), "s": [S0 * K, S1 * K], "z": [ZB * K, 40 * K], "top": [round(float(v * K), 3) for v in top[::4]], "so": float(so * K), "sy": float(sy * K)},
           "points": {"old": glo(OLD), "young": glo(YNG), "lava": glo(cones[1] + (7, -19)), "fault": glo((6, 32)), "geo": glo((2, -24)), "town": glo((-52, 2)), "cones": [glo(c) for c in cones]}}, open(os.path.join(OUT, "v_meta.json"), "w"))
print("volcano h", H.max().round(1), "land", round(float(land.mean() * 4 * HALF ** 2)), "town cells", int((town > .3).sum()))
# 預覽
sh = np.clip((-gx * -.6 + gy * .55 + .58) / np.sqrt(gx ** 2 + gy ** 2 + 1) / .85, 0, 1.2)[..., None]; c = np.where((H > 0)[..., None], np.array((120, 160, 90.)), np.where((H > -1.2)[..., None], (110, 190, 190), (35, 85, 125)))
for m, k in ((ash, (110, 90, 80)), (lavaold, (105, 95, 75)), (lava, (45, 42, 45)), (geo, (225, 210, 130)), (farm, (200, 190, 100)), (town, (230, 120, 90))): c = c * (1 - np.clip(m, 0, 1)[..., None]) + np.array(k) * np.clip(m, 0, 1)[..., None]
c = np.where((WATER > H)[..., None], (50, 130, 190), c * np.where((H > 0)[..., None], .45 + .6 * sh, 1)); a = Image.fromarray(c.clip(0, 255).astype(np.uint8)).resize((900, 900)); b = Image.open(os.path.join(OUT, "section.png")).resize((900, 435)); q = Image.new("RGB", (1800, 900)); q.paste(a, (0, 0)); q.paste(b, (900, 200)); q.save("/tmp/v.png")
