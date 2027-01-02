"""接縫處理：gen.py、gen_volcano.py 之後跑一次（blender_build.py 會讀這裡的輸出）。

1. 兩塊地形的海床合成同一片，離岸越遠越平滑，深處漸漸貼平外海海床（FLOOR），區塊四邊剛好藏到外海海床底下。
2. 重疊的地方劃定歸屬（誰的陸地近就歸誰），不會有兩層面互相穿插。
3. 河面在出海前慢慢降到海平面，水層也跟著變薄，和海水接在一起，沒有硬邊。
讀 out/*.f32，寫 out/s_height.f32、s_water.f32、s_thick.f32、s_keep.u8、sv_height.f32、sv_keep.u8；原始檔不動，可以重複執行。
"""
import json, math, os, numpy as np
from scipy import ndimage as ndi
O = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out"); rd = lambda f, *s: np.fromfile(f"{O}/{f}", "<f4").reshape(*s).astype(np.float64)
def ss(a, b, x): t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)
m = json.load(open(f"{O}/water.json")); N, HF = m["n"], m["half"]; C = 2 * HF / (N - 1); H, W = rd("height.f32", N, N), rd("water.f32", N, N)
v = json.load(open(f"{O}/v_meta.json")); VN, VF, VC = v["n"], v["half"], v["center"]; VS = 2 * VF / (VN - 1); V = rd("v_height.f32", VN, VN)
H0 = H.copy(); FLOOR = -16.75; edt = ndi.distance_transform_edt

lb_, n_ = ndi.label(H > 0); sz = np.bincount(lb_.ravel()) * C * C; speck = (H > 0) & (sz[lb_] < 2.2); H = np.where(speck, -.35, H)   # 海面上的零碎小石點拿掉

# ---------- 河面降到海平面 ----------
wet = (W > -50) & (W > H - 1.2) & (np.abs(W - m["dam"]["level"]) > 1e-3)
low = H < -.05; op = edt(edt(low) * C <= 2.6) * C <= 2.6                                   # 夠寬的水域才算海，河道不算
lab, _ = ndi.label(low & (op | ~wet)); sea0 = lab == np.bincount(lab[low & op]).argmax()
geo = np.full((N, N), 1e3); cur = sea0.copy(); geo[cur] = 0
for k in range(1, 161):                                                                     # 沿著河道量離海多遠
    nx = ndi.binary_dilation(cur, structure=ndi.generate_binary_structure(2, 1 + k % 2)) & (wet | cur); geo[nx & ~cur] = k * C * 1.15; cur = nx
cap = np.where(geo > 999, 1e3, .024 * np.clip(geo - .6, 0, None)); cap = np.where(geo > 34, 1e3, cap + 4 * ss(22, 34, geo)); W2 = np.where(wet, np.minimum(W, cap), W)
drop = np.where(wet, W - W2, 0); w_ = ndi.gaussian_filter(wet.astype(float), 3); spread = ndi.gaussian_filter(drop, 3) / np.maximum(w_, .02); near = ss(2.6, 0, edt(~wet) * C)
H = H - np.where(wet, drop, np.where(H > .05, np.minimum(spread * near, np.maximum(H - .1, 0) * .8), 0))
W2 = np.where(wet & (geo < .9), -99, W2); thick = np.clip((geo - .9) / 12, 0, 1)

# ---------- 合成一片海床 ----------
nx_ = int(round((VC[0] + VF + HF) / C)) + 1; wx = -HF + np.arange(nx_) * C; wy = HF - np.arange(N) * C; X, Y = np.meshgrid(wx, wy)
fi, fj = (VC[1] + VF - Y) / VS, (X - VC[0] + VF) / VS; inv = (fi >= 0) & (fi <= VN - 1) & (fj >= 0) & (fj <= VN - 1); inm = X <= HF + 1e-6
A = np.full((N, nx_), FLOOR * 1.6); A[:, :N] = H; B = np.where(inv, ndi.map_coordinates(V, [fi, fj], order=1, mode="nearest"), FLOOR * 1.6)
la, lb = A > 0, B > 0; da, db = edt(~la) * C, edt(~lb) * C
k_ = 2.5; h = np.clip(.5 + .5 * (A - B) / k_, 0, 1); deep = (A < -4) & (B < -4); Z = np.where(deep, B * (1 - h) + A * h + k_ * h * (1 - h), np.maximum(A, B))
land = Z > 0; off = edt(~land) * C; sea = ~land
def blur(a, s):                                                                             # 只用海裡的格子平均，岸上的高度不會滲進來
    s /= C; return ndi.gaussian_filter(np.where(sea, a, 0), s) / np.maximum(ndi.gaussian_filter(sea.astype(float), s), 1e-3)
b1, b2, b3 = blur(Z, 1.3), blur(Z, 3), blur(Z, 9); b6 = blur(Z, 5)
rough = ss(.25, .7, ndi.gaussian_filter(np.where(sea, np.abs(Z - blur(Z, 1.6)), 0), 5 / C))
reef = ss(-2.4, -1.1, b1) * (1 - rough) * ss(14, 9, off)                                    # 裙礁和潟湖的淺水平台要留著
S = Z + (b1 - Z) * ss(.5, 1.8, off); S = S + (b2 - S) * ss(2.5, 9, off) * (1 - reef); S = S + (b3 - S) * ss(10, 32, off)
S = S + (np.minimum(b6, -.25) - S) * rough * ss(.3, 2.2, off)                                # 三角洲外的雜亂海底 → 平順的前緣斜坡
S = np.where(S < 0, FLOOR * np.tanh(np.abs(S) / -FLOOR * 1.08), S)                          # 越深越平，不會在海底撞出折線
pad = np.pad(inm | inv, 1); rim = edt(pad)[1:-1, 1:-1] * C; rim = np.minimum(rim, ndi.gaussian_filter(rim, 12 / C) * ss(0, 20, rim) + rim * (1 - ss(0, 20, rim))); S = (FLOOR - .12) + (S - FLOOR + .12) * ss(.3, 34, rim) ** .8
S = np.where(sea, np.minimum(S, -.02), Z)
H2 = np.where(H > 0, H, S[:, :N]); Vx = VC[0] - VF + np.arange(VN) * VS; Vy = VC[1] + VF - np.arange(VN) * VS; VX, VY = np.meshgrid(Vx, Vy)
smp = lambda a: ndi.map_coordinates(a, [(HF - VY) / C, (VX + HF) / C], order=1, mode="nearest"); ov = edt(V <= 0) * VS; V2 = np.where(V > 0, V, V + (np.minimum(smp(S), -.02) - V) * ss(.3, 1.4, ov))
own = da <= db; ownm = edt(~own) * C <= .6; ownv = edt(own) * C <= .6                       # 交界兩邊各多留 0.6，同一片海床所以完全貼合
km = (ownm | ~inv)[:, :N] & (H2 > FLOOR - .1); kv = (smp(ownv.astype(float)) > .5) | (VX > HF); kv &= V2 > FLOOR - .1
for f, a in (("s_height", H2), ("s_water", W2), ("s_thick", thick), ("sv_height", V2)): a.astype("<f4").tofile(f"{O}/{f}.f32")
km.astype(np.uint8).tofile(f"{O}/s_keep.u8"); kv.astype(np.uint8).tofile(f"{O}/sv_keep.u8")

# ---------- 浪：離岸距離、迎浪程度（給水面材質和網站用的同一張圖） ----------
WIND = math.radians(48)                                                                     # 東北季風：浪從東北來（0=東、90=北）
q = 4; L = ~sea; L4 = L[:L.shape[0] // q * q, :L.shape[1] // q * q].reshape(L.shape[0] // q, q, L.shape[1] // q, q).mean((1, 3)) > .5; cc = C * q; P = 70
Lp = np.pad(L4, int(P / cc) + 2).astype(float); o0 = int(P / cc) + 2; expo = np.zeros(L4.shape); wsum = 0
for da_ in np.radians(np.arange(-180, 180, 15)):                                            # 往每個方向看 70 單位，有沒有陸地擋住
    w = .12 + .88 * max(0, math.cos(da_)) ** 1.5; vis = np.ones(L4.shape)
    for r_ in np.arange(cc * 1.5, P, cc * 1.5):
        di, dj = -int(round(math.sin(WIND + da_) * r_ / cc)), int(round(math.cos(WIND + da_) * r_ / cc)); vis = np.minimum(vis, 1 - Lp[o0 + di:o0 + di + L4.shape[0], o0 + dj:o0 + dj + L4.shape[1]] * (1 - .6 * r_ / P))
    expo += w * vis; wsum += w
expo = ndi.zoom(ndi.gaussian_filter(expo / wsum, 1.2), q, order=1); ex = np.ones(Z.shape); ex[:expo.shape[0], :expo.shape[1]] = expo[:Z.shape[0], :Z.shape[1]]; ex = ss(.30, .85, ex)
offs = ndi.gaussian_filter(edt(~(land & ~np.pad(wet, ((0, 0), (0, nx_ - N))))) * C, 1.2); wave = np.stack([np.clip(offs / 24, 0, 1), ex, np.clip(-S / 16, 0, 1)], 2).astype("<f4"); wave.tofile(f"{O}/wave.f32")
json.dump({"w": nx_, "h": N, "x0": -HF, "y1": HF, "cell": C, "wind": WIND}, open(f"{O}/wave.json", "w")); gyw, gxw = np.gradient(ndi.gaussian_filter(np.where(wet, W2, 0), 2) / np.maximum(ndi.gaussian_filter(wet.astype(float), 2), .05), C)
(ss(.16, .5, ndi.gaussian_filter(np.hypot(gxw, gyw), 2) * wet) * ss(30, 40, geo)).astype("<f4").tofile(f"{O}/s_rapid.f32")

# ---------- 自我檢查：不合格就停 ----------
bad = []
def chk(n, ok, *a): print("OK  " if ok else "!!  ", n, *a); ok or bad.append(n)
e = S[rim < .6]; chk("區塊外緣藏到外海海床下", e.max() <= FLOOR + .02, e.max().round(3))
for n, a, c in (("主島", H2, C), ("火山島", V2, VS)):
    g = np.degrees(np.arctan(np.hypot(*np.gradient(a, c)))); u = ndi.binary_erosion(a < -.3, iterations=2); o_ = edt(a <= 0) * c; u2 = u & (o_ > 3)
    chk(n + "離岸 3 單位外的水下最陡坡", np.percentile(g[u2], 99.9) < 48, np.percentile(g[u2], 99.9).round(1)); print("      全部水下 p99", np.percentile(g[u], 99).round(1))
d = np.abs(ndi.map_coordinates(V2, [fi, fj], order=1, mode="nearest") - S)[inv & ownm & ownv & sea & (off > 2)]; chk("兩塊交界高度差", d.max() < .05, d.max().round(4))
sh = wet & (W2 > -50); tip = sh & (geo < 1.6); chk("河面末端高出海面", W2[tip].max() < .04, W2[tip].max().round(3)); chk("陸地沒有被改掉", ((((H > 0) != (H2 > 0)) & ~wet & km).sum() == 0) & ((((V > 0) != (V2 > 0)) & kv).sum() == 0))
r = H2[sh & (geo < 30)] - W2[sh & (geo < 30)]; print("      河口水深 p50", (-np.median(r)).round(2), "河寬變化", round(float(((H2 < W2) & wet).sum() / max(1, ((H0 < W) & wet & (geo >= .9)).sum())), 3))
if os.environ.get("PNG"):
    from PIL import Image
    z = np.clip(S / FLOOR, 0, 1) ** .6; gy, gx = np.gradient(S * 3, C); l = np.clip(.75 - .25 * gx + .25 * gy, .3, 1.2); im = np.where(sea[..., None], np.stack([40 + 120 * (1 - z), 90 + 120 * (1 - z), 130 + 80 * (1 - z)], 2) * l[..., None], 90); z0 = np.clip(np.maximum(A, B) / FLOOR, 0, 1) ** .6; gy, gx = np.gradient(np.maximum(np.maximum(A, B), FLOOR) * 3, C); l = np.clip(.75 - .25 * gx + .25 * gy, .3, 1.2)
    i0 = np.where((np.maximum(A, B) <= 0)[..., None], np.stack([40 + 120 * (1 - z0), 90 + 120 * (1 - z0), 130 + 80 * (1 - z0)], 2) * l[..., None], 90); Image.fromarray(np.vstack([i0, im]).clip(0, 255).astype(np.uint8)).resize((976, 1536)).save("/tmp/seabed.png")
if bad: raise SystemExit("接縫檢查沒過：" + "、".join(bad))
