"""把 out/height.npy 畫成概念地圖（暈渲＋分層設色＋河流＋中文標示）。"""
import json, os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont

D = os.path.join(os.path.dirname(__file__), "out")
H = np.load(os.path.join(D, "height.npy")); meta = json.load(open(os.path.join(D, "water.json")))
N = H.shape[0]; HALF = meta["half"]; cell = 2 * HALF / (N - 1)
gy, gx = np.gradient(H, cell)
lx, ly, lz = -0.6, 0.55, 0.58
nrm = np.sqrt(gx ** 2 + gy ** 2 + 1)
shade = np.clip((-gx * lx + gy * ly + lz) / nrm / 0.85, 0, 1.2)   # gy: 列往南，北光取 +gy
stops = [(-20, (22, 58, 92)), (-6, (40, 98, 140)), (-0.01, (120, 186, 205)), (0, (226, 214, 168)), (1.5, (150, 186, 110)),
         (8, (110, 160, 88)), (18, (150, 150, 92)), (30, (150, 120, 88)), (42, (170, 160, 150)), (56, (240, 238, 232))]
hs = np.array([s[0] for s in stops]); cs = np.array([s[1] for s in stops], float)
col = np.stack([np.interp(H, hs, cs[:, k]) for k in range(3)], -1)
land = H > 0
col = np.where(land[..., None], col * (0.55 + 0.55 * shade[..., None]), col)
img = Image.fromarray(np.clip(col, 0, 255).astype(np.uint8)).resize((1400, 1400), Image.LANCZOS)
dr = ImageDraw.Draw(img); S = 1400 / (2 * HALF)
def P(x, y): return ((x + HALF) * S, (HALF - y) * S)
for r in meta["rivers"].values():
    pts = [P(*p) for p in r["xy"]]
    for i in range(len(pts) - 1):
        w = r["w"][0] + (r["w"][1] - r["w"][0]) * i / len(pts)
        dr.line([pts[i], pts[i + 1]], fill=(46, 120, 200), width=max(2, int(w * S * 1.2)))
for p in meta["distributaries"]:
    dr.line([P(*q) for q in p], fill=(46, 120, 200), width=3)
dx, dy = P(*meta["dam"]["xy"]); dr.rectangle([dx - 7, dy - 3, dx + 7, dy + 3], fill=(90, 90, 90))
font = ImageFont.truetype("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 26, index=2) if os.path.exists("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc") else ImageFont.load_default()
labels = {"crest": "褶皺山脈主稜", "gorge": "V 形峽谷", "fan": "沖積扇", "oxbow": "曲流・牛軛湖", "delta": "三角洲・港市",
          "basin": "盆地都市", "lagoon": "潟湖・沙洲", "terraces": "河階", "marineTerrace": "斷層海岸・海階",
          "islet": "火山離島・珊瑚礁", "riceTerrace": "梯田", "tea": "茶園"}
for k, t in labels.items():
    x, y = P(*meta["points"][k])
    dr.ellipse([x - 6, y - 6, x + 6, y + 6], fill=(255, 255, 255), outline=(20, 30, 40), width=2)
    bb = dr.textbbox((x + 10, y - 16), t, font=font)
    dr.rectangle([bb[0] - 5, bb[1] - 3, bb[2] + 5, bb[3] + 3], fill=(20, 32, 44))
    dr.text((x + 10, y - 16), t, font=font, fill=(255, 255, 255))
x, y = P(*meta["dam"]["xy"]); dr.text((x + 10, y + 4), "水庫・水壩", font=font, fill=(20, 30, 40))
dr.text((30, 24), "N ↑", font=font, fill=(255, 255, 255))
out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(D, "map.png")
img.save(out); print(out)
