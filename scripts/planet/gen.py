"""鴨到餃・地理星球：產生虛構星球的大陸、地形、粗略氣候與景觀帶貼圖。

用法：python3 scripts/planet/gen.py   （需要 numpy、Pillow；輸出到 public/planet/，結果進 git）
這是教學用的簡化模型，不是正式的氣候模擬。改了這支程式要重新執行並一起提交輸出的貼圖。"""
import numpy as np, os, json
from PIL import Image, ImageDraw, ImageFilter
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "public", "planet"); os.makedirs(OUT, exist_ok=True)
W, H = 2048, 1024
lon = np.linspace(-180, 180, W, endpoint=False) + 180 / W
lat = np.linspace(90, -90, H, endpoint=False) - 90 / H
LON, LAT = np.meshgrid(lon, lat)
rl, rp = np.radians(LON), np.radians(LAT)
X, Y, Z = np.cos(rp) * np.cos(rl), np.cos(rp) * np.sin(rl), np.sin(rp)

def vnoise(x, y, z, seed=0):
    ix, iy, iz = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64), np.floor(z).astype(np.int64)
    fx, fy, fz = x - ix, y - iy, z - iz
    ux, uy, uz = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy), fz * fz * (3 - 2 * fz)
    def h(a, b, c):
        v = (a * 73856093) ^ (b * 19349663) ^ (c * 83492791) ^ (seed * 2654435761)
        v = (v ^ (v >> 13)) * 1274126177
        return ((v ^ (v >> 16)) & 0xFFFFFF) / 0xFFFFFF
    r = 0
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                w = (ux if dx else 1 - ux) * (uy if dy else 1 - uy) * (uz if dz else 1 - uz)
                r = r + w * h(ix + dx, iy + dy, iz + dz)
    return r

def fbm(f, oct=5, seed=0):
    v, a, t = 0, .5, 0
    for o in range(oct):
        v = v + a * vnoise(X * f + 31.7, Y * f + 11.3, Z * f + 5.1, seed + o); t += a; f *= 2.03; a *= .5
    return v / t

def px(lo, la): return ((lo + 180) / 360 * W, (90 - la) / 180 * H)

def raster(polys, blur=0):
    im = Image.new("L", (W, H), 0); d = ImageDraw.Draw(im)
    for p in polys: d.polygon([px(*q) for q in p], fill=255)
    if blur: im = im.filter(ImageFilter.GaussianBlur(blur))
    return np.asarray(im, dtype=np.float32) / 255

def ellipse(lo, la, rx, ry, n=24):
    return [(lo + rx * np.cos(t), la + ry * np.sin(t)) for t in np.linspace(0, 2 * np.pi, n, endpoint=False)]

# ---------------- 大陸（暫名） ----------------
CONT = {
 # 北大陸：一整塊橫跨西岸、內陸、世界屋脊與東岸季風區；南緣面對赤道的「中央海」
 "北大陸": [(-60,48),(-52,58),(-40,66),(-20,72),(10,70),(30,76),(60,74),(90,78),(120,74),(150,68),(162,60),(150,54),(140,46),(132,40),(128,33),(122,27),(116,22),(108,20),(100,23),(92,24),(84,26),(76,25),(68,23),(60,22),(57,15),(50,11),(43,15),(38,23),(30,24),(18,22),(6,21),(-6,22),(-18,24),(-26,30),(-34,34),(-44,38),(-56,42)],
 "西北長半島": [(-30,62),(-18,60),(-8,64),(0,70),(-10,73),(-24,70)],
 "西方大島": [(-70,52),(-62,50),(-60,56),(-66,59)],
 # 次大陸：一塊正往北漂向世界屋脊的島狀陸塊（板塊碰撞的現在進行式）
 "次大陸": [(66,20),(78,22),(90,21),(94,14),(88,6),(80,3),(72,6),(66,12)],
 "南大陸": [(-28,4),(-10,8),(10,6),(26,9),(40,6),(56,2),(62,-6),(58,-16),(50,-24),(40,-34),(28,-40),(14,-38),(4,-30),(-4,-22),(-14,-16),(-24,-10),(-32,-2)],
 # 新大陸：一條從西北斜向東南的長大陸，不靠地峽分成兩半
 "新大陸": [(-170,64),(-150,70),(-120,72),(-96,66),(-88,56),(-92,46),(-86,36),(-80,26),(-74,16),(-66,8),(-54,0),(-46,-8),(-44,-20),(-50,-30),(-58,-40),(-64,-50),(-70,-55),(-76,-50),(-80,-40),(-84,-30),(-90,-20),(-98,-10),(-106,0),(-114,10),(-122,20),(-130,30),(-138,40),(-148,48),(-160,54),(-172,58)],
 "孤陸": [(108,-18),(120,-14),(132,-12),(146,-16),(154,-24),(152,-34),(140,-40),(126,-38),(114,-34),(106,-26)],
 "雙島北": [(164,-36),(172,-38),(170,-43),(162,-42)],
 "雙島南": [(158,-44),(166,-45),(163,-50),(156,-49)],
 "東方島弧": [(132,30),(138,33),(145,36),(149,42),(147,46),(143,40),(137,35),(132,32)],
 "群島1": [(104,6),(112,9),(114,3),(108,0)],
 "群島2": [(112,-2),(122,2),(126,-3),(118,-7)],
 "群島3": [(124,6),(132,8),(132,14),(126,15)],
 "群島4": [(98,-1),(106,-4),(112,-9),(104,-9)],
 "裂谷火山島": [(-78,57),(-70,57),(-71,60),(-77,60)],
 "家鄉島": ellipse(125, 23.6, 1.1, 2.0),
}
for i, (lo, la) in enumerate([(-152, 18), (-148.5, 17.2), (-157, 20.5), (-162, 23), (-168, 25.5)]):
    CONT[f"熱點島{i}"] = ellipse(lo, la, .9 - i * .12, .7 - i * .1, 12)
INLAND_SEA = [(-12,32),(0,30.5),(12,31),(22,33),(26,37),(20,41),(8,42.5),(-4,41.5),(-12,38),(-16,35)]
STRAIT = [(7,19),(13,19),(13,32),(7,32)]
GULF = [(49,22),(52,17),(56,18),(55,22),(51,24)]
SEAS = [INLAND_SEA, STRAIT, GULF]

warp = (fbm(2.0, 5, 7) - .5) * 110 + (fbm(8, 4, 8) - .5) * 34
warp2 = (fbm(2.0, 5, 9) - .5) * 80 + (fbm(8, 4, 10) - .5) * 34
def blur(a, r):
    return np.asarray(Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(r)), dtype=np.float32) / 255
base = raster(list(CONT.values()))
sea = raster(SEAS)
# 用雜訊扭曲取樣位置，讓海岸線不規則
ii = np.clip((np.arange(H)[:, None] + warp2).astype(int), 0, H - 1)
jj = (np.arange(W)[None, :] + warp.astype(int)) % W
land = base[ii, jj] * (1 - sea[ii, jj])
land = blur(land, 7); land = np.clip(land + (fbm(10, 5, 3) - .5) * 1.1 + (fbm(30, 3, 4) - .5) * .5, 0, 1)
antarctica = (LAT < -66 + (fbm(3, 5, 11) - .5) * 16).astype(np.float32)
land = np.maximum(land, antarctica)
M = (land > .5).astype(np.float32)

def blur(a, r):
    return np.asarray(Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(r)), dtype=np.float32) / 255

inland = blur(M, 6)          # 0 海岸附近 … 1 內陸
cont = blur(M, 40)           # 大陸度
shelf = blur(M, 10)

# ---------------- 地形 ----------------
def seg_dist(lo, la, a, b):
    ax, ay = a; bx, by = b; c = np.cos(np.radians((ay + by) / 2))
    dx, dy = (bx - ax) * c, by - ay; qx, qy = (lo - ax) * c, la - ay
    t = np.clip((qx * dx + qy * dy) / (dx * dx + dy * dy + 1e-9), 0, 1)
    return np.hypot(qx - t * dx, qy - t * dy)

def ridge(pts, height, w):
    d = np.full(LON.shape, 1e9)
    for a, b in zip(pts[:-1], pts[1:]): d = np.minimum(d, seg_dist(LON, LAT, a, b))
    return height * np.exp(-(d / w) ** 2)

RIDGES = [
 ([(66,30),(74,28),(84,26.6),(94,27),(102,29.5)], 4300, 1.4),
 ([(-150,62),(-141,50),(-134,40),(-124,28),(-112,12),(-100,-4),(-93,-16),(-86,-30),(-80,-40),(-76,-48)], 3300, 2.4),
 ([(-92,34),(-94,50)], 1400, 2.2),
 ([(-14,43.5),(-6,45.5),(4,45.8),(12,44.6),(18,43)], 3300, 1.3),
 ([(-24,63),(-14,66),(-8,70)], 1800, 1.8),
 ([(40,48),(42,66)], 1000, 1.8),
 ([(45,2),(44,-10),(40,-26)], 1900, 3.6),
 ([(150,-18),(151,-28),(148,-36)], 1500, 1.8),
 ([(158,-48),(166,-44)], 3000, .9),
 ([(133,31),(140,34),(146,37.5),(148.5,44)], 2600, .9),
 ([(125.2,25.3),(124.7,22.2)], 3600, .5),
 ([(42,31),(54,28),(64,30)], 2400, 2.2),
 ([(70,8),(68,18)], 1200, 1.2),
 ([(-8,-24),(0,-34)], 900, 2.5),
]
PLATEAUS = [([(70,28),(100,27),(103,36),(82,38),(72,35)], 2900), ([(42,27),(62,26),(64,33),(44,34)], 1100),
            ([(30,-14),(52,-12),(48,-30),(32,-32)], 1000), ([(-128,36),(-114,30),(-108,44),(-120,48)], 1500),
            ([(100,34),(112,34),(112,40),(102,40)], 1300)]
elev = 150 + 700 * inland ** 1.3 * fbm(5, 5, 21)
RG = np.clip(1 - np.abs(fbm(30, 5, 35) - .5) * 7, 0, 1)  # 稜脊雜訊：讓山脈有一條條山稜和谷地
for pts, hgt, w in RIDGES: elev += ridge(pts, hgt, w) * (.4 + .5 * fbm(14, 4, 33) + .55 * RG ** 2)
for poly, hgt in PLATEAUS: elev += blur(raster([poly]), 22) * hgt
elev += (fbm(22, 4, 41) - .5) * 600 * (.3 + inland)
elev = np.where(LAT < -66, 2400 * blur(antarctica, 10) + 200, elev)
# 海底：大陸棚、深海、中洋脊、海溝
ocean = -200 - 4300 * (1 - shelf) ** .8
ocean += ridge([(-74,70),(-72,42),(-60,15),(-38,-10),(-34,-40),(-30,-60)], 700, 3.5)
ocean += ridge([(153,46),(150,36),(142,24),(136,14)], -4500, 1.2)
ocean += ridge([(-104,-6),(-94,-22),(-84,-44)], -3500, 1.5)
ELEV = np.where(M > .5, np.maximum(elev, 5), np.minimum(ocean + (fbm(18, 3, 51) - .5) * 600, -30))

# ---------------- 粗略氣候 ----------------
alat = np.abs(LAT)
def shiftmean(a, deg_from, deg_to, step=2):
    acc = 0; n = 0
    for d in range(deg_from, deg_to + 1, step):
        acc = acc + np.roll(a, int(d / 360 * W), axis=1); n += 1
    return acc / n
oceanW = 1 - shiftmean(M, 2, 14)          # 西邊是海（向東位移陣列 = 取西側的值）
oceanE = 1 - shiftmean(M, -14, -2)
westc, eastc = oceanW * M, oceanE * M
elev_land = np.where(M > .5, ELEV, 0)
upW = np.maximum.reduce([np.roll(elev_land, int(d / 360 * W), axis=1) for d in range(3, 16, 2)])
upE = np.maximum.reduce([np.roll(elev_land, -int(d / 360 * W), axis=1) for d in range(3, 16, 2)])

monsoon = np.exp(-((LAT - 15) / 10) ** 2) * np.exp(-((LON - 84) / 22) ** 2)
eastasia = np.exp(-((LAT - 31) / 10) ** 2) * np.exp(-((LON - 118) / 14) ** 2)
T = 28 - 44 * (alat / 90) ** 1.7 - 10 * np.clip((alat - 60) / 30, 0, 1) ** 2 - 3 * cont * (alat > 30)
T += np.where((alat > 15) & (alat < 35), -3 * westc + 2 * eastc, 0)
T += 5 * westc * np.exp(-((LAT - 56) / 12) ** 2) * (LON > -70) * (LON < -10)
T -= 6.5 * np.maximum(ELEV, 0) / 1000
# 中緯度西風帶：海洋的影響從大陸西岸一路深入內陸（像西歐），冬天比同緯度的內陸暖很多
# dW：往西走幾度會碰到海（風從海上吹來走了多遠）
dW = np.full(M.shape, 60.0, np.float32)
for d in range(60, 0, -1):
    dW = np.where(np.roll(M, int(d / 360 * W), axis=1) < .5, d, dW)
westerly = np.exp(-dW / 25) * M * np.exp(-((alat - 52) / 14) ** 2)
T += 3 * westerly + 3 * cont * (alat > 30) * westerly
A = (1 + .65 * alat) * (.2 + .8 * cont) * np.clip(1 - .3 * westc - .8 * westerly, .2, 1)
# 大陸東岸冬天吹來自內陸的冷風，冬夏溫差比同緯度的西岸大（例如家鄉島、東方島弧）
A += 9 * eastc * np.exp(-((alat - 32) / 12) ** 2) + 6 * eastasia
Tw, Tc = T + A / 2, T - A / 2

P = 2300 * np.exp(-(LAT / 9) ** 2) + 950 * np.exp(-((alat - 50) / 12) ** 2) + 350 - 550 * np.exp(-((alat - 25) / 7) ** 2)
P += 1300 * eastc * np.exp(-((alat - 28) / 12) ** 2)
P += 800 * westc * np.exp(-((alat - 52) / 10) ** 2)
P *= 1 - .55 * cont * (1 - np.exp(-(LAT / 11) ** 2))
P += 1500 * monsoon + 800 * eastasia
sw = np.clip((upW - 1200) / 1800, 0, 1) * ((alat > 33) & (alat < 66))
se = np.clip((upE - 1200) / 1800, 0, 1) * (alat < 30)
sh = blur(np.maximum(sw, se), 10)
P = P * (1 - .65 * sh)
P += np.where(upW > ELEV + 800, 0, 0)
P = np.maximum(P * (.7 + .6 * fbm(5, 4, 61)), 40)

# ---------------- 氣候類型（簡化柯本） ----------------
# 地中海型：大陸西岸（東邊有大片陸地，不算小島），或內海沿岸
landE = shiftmean(M, -40, -6, 4)
inl = blur(raster([INLAND_SEA])[ii, jj], 14)  # 跟海岸線用同樣的扭曲
cs_zone = (((westc > .25) & (landE > .55)) | (inl > .12)) & (alat > 30) & (alat < 45)
cw_zone = (eastasia > .3) | (monsoon > .35)
CLS = np.full(LON.shape, "", dtype=object)
dry_th = 20 * np.maximum(T, 0) + 140
cls = np.empty(LON.shape, dtype="<U4")
cls[:] = "Cfb"
cls[(Tc > -3) & (Tw > 22)] = "Cfa"
cls[(Tc > -3) & (Tw <= 22)] = "Cfb"
cls[(Tc > -3) & cw_zone & (Tc < 18)] = "Cw"
cls[(Tc > -3) & cs_zone] = "Cs"
cls[(Tc <= -3) & (Tw >= 18)] = "Dfa"
cls[(Tc <= -3) & (Tw < 18)] = "Dfc"
isA = Tc >= 18
cls[isA & (P >= 2000)] = "Af"
cls[isA & (P < 2000) & (monsoon > .3)] = "Am"
cls[isA & (P < 2000) & (monsoon <= .3)] = "Aw"
cls[isA & (P >= 2000) & (alat > 10)] = "Am"
dry = P < dry_th
cls[dry] = np.where(T[dry] > 18, "BSh", "BSk")
vdry = P < dry_th / 2
cls[vdry] = np.where(T[vdry] > 18, "BWh", "BWk")
cls[Tw < 10] = "ET"
cls[Tw < 0] = "EF"
cls[(ELEV > 2500 + (fbm(9, 3, 77) - .5) * 600) & (M > .5) & (Tw >= 0)] = "H"

NAMES = {"Af":"熱帶雨林","Am":"熱帶季風","Aw":"熱帶莽原","BWh":"熱沙漠","BWk":"冷沙漠","BSh":"熱草原","BSk":"冷草原",
         "Cs":"地中海型","Cw":"溫帶季風（冬乾）","Cfa":"副熱帶濕潤","Cfb":"溫帶海洋性","Dfa":"溫帶大陸性","Dfc":"副極地針葉林",
         "ET":"苔原","EF":"冰原","H":"高地"}
PAL = {"Af":(24,92,40),"Am":(44,112,46),"Aw":(150,160,70),"BWh":(222,196,138),"BWk":(198,180,140),"BSh":(196,172,104),
       "BSk":(176,166,116),"Cs":(150,150,78),"Cw":(96,140,60),"Cfa":(70,130,56),"Cfb":(88,140,78),"Dfa":(104,128,70),
       "Dfc":(46,84,58),"ET":(150,146,124),"EF":(242,245,248),"H":(150,138,118)}
KEYS = list(PAL.keys())
idx = np.zeros(LON.shape, dtype=np.int32)
for i, k in enumerate(KEYS): idx[cls == k] = i
pal = np.array([PAL[k] for k in KEYS], dtype=np.float32)
landcol = pal[idx]
# 高山雪線
# 景觀帶之間柔和過渡
lc = Image.fromarray(landcol.astype(np.uint8)).filter(ImageFilter.GaussianBlur(3.5))
landcol = np.asarray(lc, dtype=np.float32)
snow = (np.clip((ELEV - (6000 - 52 * alat) + (fbm(26, 4, 79) - .5) * 1600) / 900, 0, 1) * np.clip((RG - .5) * 3.2, 0, 1) * .85)[..., None] * (M[..., None] > .5)
landcol = landcol * (1 - snow) + np.array([245, 247, 250]) * snow
landcol *= (.9 + .2 * fbm(40, 3, 71))[..., None]
d = np.clip(-ELEV / 5000, 0, 1)[..., None]
oceancol = np.array([76, 178, 186]) * (1 - d ** .45) + np.array([16, 56, 112]) * d ** .45
seaice = (Tw < -2) & (M < .5)
oceancol[seaice] = [225, 233, 240]
col = np.where(M[..., None] > .5, landcol, oceancol)
# 地形陰影（給 2D 地圖用）
gy, gx = np.gradient(np.where(M > .5, ELEV, 0))
shade = np.clip(1 + (-gx * .6 - gy * .9) / 900, .6, 1.35)[..., None]
col2d = np.where(M[..., None] > .5, col * shade, col)


# ---------------- 輸出 ----------------
def fill(c, m, r):
    """把顏色往遮罩外延伸幾個像素，讓 3D 用平滑的海陸遮罩混合時，海岸線不會有鋸齒或亮邊"""
    num = np.stack([np.asarray(Image.fromarray(np.clip(c[..., k] * m, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(r)), dtype=np.float32) for k in range(3)], -1)
    den = np.asarray(Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(r)), dtype=np.float32)[..., None] / 255
    return np.where(m[..., None] > .5, c, num / np.maximum(den, 1e-3))

def save(a, name, sizes=(4096, 2048), mode=None, q=88):
    """每張貼圖輸出兩種寬度：-4k 給電腦、-2k 給手機與輕量模式（放大用雙三次，避免海岸亮邊）"""
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), mode)
    for w in sizes:
        r = im.resize((w, w // 2), Image.BICUBIC) if w != im.width else im
        tag = "4k" if w == 4096 else "2k" if w == 2048 else str(w)
        if name.endswith(".jpg"): r.convert("RGB" if r.mode != "L" else "L").save(f"{OUT}/{name[:-4]}-{tag}.jpg", quality=q, optimize=True, progressive=True)
        else: r.save(f"{OUT}/{name[:-4]}-{tag}.png", optimize=True)

save(fill(landcol, M, 5), "land.jpg")
save(fill(oceancol, 1 - M, 5), "ocean.jpg")
save(blur(M, 1.2) * 255, "mask.png", mode="L")
# 氣候類型圖層：不模糊，邊界清楚
KPAL = {"Af":(30,60,220),"Am":(40,120,240),"Aw":(90,170,240),"BWh":(230,50,40),"BWk":(240,150,140),"BSh":(240,160,20),"BSk":(245,215,110),
        "Cs":(240,235,40),"Cw":(140,230,140),"Cfa":(190,235,80),"Cfb":(90,200,60),"Dfa":(40,220,225),"Dfc":(20,120,130),"ET":(175,175,175),"EF":(235,240,245),"H":(150,105,85)}
kpal = np.array([KPAL[k] for k in KEYS], dtype=np.float32)
save(np.where(M[..., None] > .5, kpal[idx], 0), "koppen.png", sizes=(2048,))
save(np.clip(ELEV, 0, 8000) / 8000 * 255, "relief.png", mode="L")
hab = np.isin(cls, ["Af","Am","Aw","BSh","BSk","Cs","Cw","Cfa","Cfb","Dfa"]) & (M > .5) & (ELEV < 2500)
coast = np.clip(1 - inland * 1.4, 0, 1)
cl = np.clip((fbm(34, 3, 83) - .58) * 7, 0, 1) * np.clip((fbm(10, 3, 85) - .42) * 3, 0, 1)
lights = hab * cl * (.35 + .65 * coast) * (.4 + .6 * np.clip(P / 1500, 0, 1))
save(np.clip(lights, 0, 1) * 255, "lights.jpg", sizes=(2048,), q=90)
clouds = np.clip((fbm(6, 6, 91) - .5) * 3 + .15 * np.exp(-(LAT / 8) ** 2) + .25 * np.exp(-((alat - 55) / 10) ** 2) - .2 * np.exp(-((alat - 25) / 8) ** 2), 0, 1)
save(clouds * 255, "clouds.jpg", sizes=(2048,), q=85)
# 沒有 WebGL 時用的 2D 地圖（加地形陰影）
gy, gx = np.gradient(np.where(M > .5, ELEV, 0))
shade = np.clip(1 + (-gx * .6 - gy * .9) / 900, .6, 1.35)[..., None]
save(np.where(M[..., None] > .5, col * shade, col), "map.jpg", sizes=(2048,), q=84)

# 點地圖查氣候用的格點資料（360×180，每格 8 bytes，小端序）：
# u8 氣候類型序號、i8 最暖月均溫、i8 最冷月均溫、u8 雨季型態(+127 夏雨 … -127 冬雨，存成 i8)、u16 年雨量 mm、i16 海拔 m
GW, GH = 360, 180
ys = ((np.arange(GH) + .5) / GH * H).astype(int); xs = ((np.arange(GW) + .5) / GW * W).astype(int)
sub = lambda a: a[ys][:, xs]
seas = np.zeros(LON.shape, np.float32)
seas += .75 * np.clip(monsoon * 2.2, 0, 1) + .55 * np.clip(eastasia * 2, 0, 1)
seas += np.where(np.isin(cls, ["Aw", "BSh", "Cw", "Am"]), .55, 0) + np.where(cls == "Dfa", .3, 0)
seas -= np.where(cls == "Cs", 1.4, 0) + .35 * westc * ((alat > 40) & (alat < 65))
seas = np.clip(seas, -.9, .9)
rec = np.zeros((GH, GW), dtype=[("c", "u1"), ("tw", "i1"), ("tc", "i1"), ("s", "i1"), ("p", "<u2"), ("e", "<i2")])
rec["c"] = sub(idx); rec["tw"] = np.clip(np.round(sub(Tw)), -100, 100); rec["tc"] = np.clip(np.round(sub(Tc)), -100, 100)
rec["s"] = np.round(sub(seas) * 127); rec["p"] = np.clip(np.round(sub(P)), 0, 65000); rec["e"] = np.clip(np.round(sub(ELEV)), -11000, 9000)
rec.tofile(f"{OUT}/climate.bin")
json.dump({"keys": KEYS, "names": NAMES, "pal": {k: list(v) for k, v in KPAL.items()}, "grid": [GW, GH]}, open(f"{OUT}/legend.json", "w"), ensure_ascii=False)
# 每種類型的陸地覆蓋比例（確認每一類都有出現）
AW = np.cos(rp)  # 依緯度加權，算的是面積比例而不是像素比例
share = {NAMES[k]: round(float((((cls == k) & (M > .5)) * AW).sum() / max(1, ((M > .5) * AW).sum()) * 100), 1) for k in KEYS}
print(json.dumps(share, ensure_ascii=False))
# 檢查 content/planet.ts 裡每個地點是否落在對的海陸上（-- land / sea 標籤）
import re
txt = open(os.path.join(ROOT, "content", "planet.ts"), encoding="utf-8").read() if os.path.exists(os.path.join(ROOT, "content", "planet.ts")) else ""
for name, lo, la, want in re.findall(r"name: '([^']+)'[^\n]*?at: \[(-?[\d.]+), (-?[\d.]+)\], on: '(land|sea)'", txt):
    x, y = px(float(lo), float(la)); v = M[int(y) % H, int(x) % W] > .5
    ok = v == (want == "land")
    print(("  ok " if ok else "  !! ") + f"{name} ({lo},{la}) 是{'陸地' if v else '海洋'}，{NAMES[KEYS[idx[int(y) % H, int(x) % W]]]}，海拔 {int(ELEV[int(y) % H, int(x) % W])} m")
