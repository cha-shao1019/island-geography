"""在剖面算圖上加中文標註（位置由 v_meta.json 的座標換算到相機畫面）。用法：label_section.py 輸入 輸出"""
import json, math, sys, os
import numpy as np
from PIL import Image, ImageDraw, ImageFont
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out"); m = json.load(open(os.path.join(D, "v_meta.json")))["section"]; im = Image.open(sys.argv[1]).convert("RGB"); W, H = im.size
cam, tgt, lens = np.array((6, -150, 34.)), np.array((0, 12, -5.)), 32; f = tgt - cam; f /= np.linalg.norm(f); r = np.cross(f, (0, 0, 1)); r /= np.linalg.norm(r); u = np.cross(r, f)
def P(s, z, t=0): d = np.array((s, t, z)) - cam; k = lens / 36 * W / (d @ f); return W / 2 + d @ r * k, H / 2 - d @ u * k
KK = json.load(open(os.path.join(D, "v_meta.json")))["k"]; so, sy = m["so"] / KK, m["sy"] / KK; k = W / 1600; F = ImageFont.truetype("/usr/share/fonts/opentype/noto/NotoSansCJK-Medium.ttc", int(23 * k), index=3); d = ImageDraw.Draw(im)
for txt, a, b in [("破火山口湖", (so, 7.6, 3), (so - 6, 27)), ("破火山口的環狀斷層", (so - 10.6, 0), (so - 47, 21)), ("冷卻的老岩漿庫（侵入岩）", (so - 6, -26), (so - 30, -38)), ("熔岩與火山灰交替成層", (sy + 9, 9), (sy + 20, 29)), ("火山通道", (sy, 3), (sy - 17, 29)),
                  ("岩脈", (sy + 9.6, -4), (sy + 30, -1)), ("岩床", (sy + 15, -8.6), (sy + 36, -9.5)), ("岩漿庫", (sy + 9, -25), (sy + 32, -25)), ("來自更深處的岩漿", (sy - 1.5, -37), (sy + 24, -38)), ("海洋地殼", None, (so - 42, -20))]:
    x, y = P(*b); bb = d.textbbox((0, 0), txt, font=F); w, h = bb[2] - bb[0], bb[3] - bb[1]; lx = x if a is None or P(*a)[0] < x else x + w
    if a: p = P(*a); d.line([p, (lx, y + h * .7)], fill=(20, 22, 26), width=int(4 * k)); d.line([p, (lx, y + h * .7)], fill=(250, 248, 240), width=max(1, int(1.6 * k))); d.ellipse([p[0] - 4 * k, p[1] - 4 * k, p[0] + 4 * k, p[1] + 4 * k], fill=(250, 248, 240))
    d.rectangle([x - 8 * k, y - 5 * k, x + w + 8 * k, y + h + 12 * k], fill=(24, 27, 32)); d.text((x, y - bb[1] + 2 * k), txt, font=F, fill=(250, 248, 240))
im.save(sys.argv[2], quality=90)
