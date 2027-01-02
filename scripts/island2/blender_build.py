# 家鄉島第二版：在 Blender 建出地形、海、河流、水庫、水壩，並從斜角算預覽圖。
# 在 Blender 的 Python 主控台：
#   exec(open(r"C:/Users/User/Downloads/CLAUDE/island-blender/v2/blender_build.py", encoding="utf8").read())
import bpy, bmesh, os, json, math, time
import numpy as np
from mathutils import Vector

BASE = os.environ.get("ISLAND_DIR") or r"C:\Users\User\Downloads\CLAUDE\island-blender\v2"
TREE = float(os.environ.get("TREE", "0.46")); SAMPLES = int(os.environ.get("SPP", "96")); RES_X = int(os.environ.get("RX", "1600"))
OUT = os.path.join(BASE, "out"); os.makedirs(OUT, exist_ok=True)
LOG = open(os.path.join(OUT, "log.txt"), "w", encoding="utf8")
def log(*a):
    s = " ".join(str(x) for x in a); print(s); LOG.write(s + "\n"); LOG.flush()
T0 = time.time()
meta = json.load(open(os.path.join(BASE, "water.json"), encoding="utf8"))
N = meta["n"]; HALF = meta["half"]; CELL = 2 * HALF / (N - 1)
H = np.fromfile(os.path.join(BASE, "s_height.f32"), dtype="<f4").reshape(N, N)
WAT = np.fromfile(os.path.join(BASE, "s_water.f32"), dtype="<f4").reshape(N, N)
FARM, CITY, BARE, MARSH = np.fromfile(os.path.join(BASE, "masks.f32"), dtype="<f4").reshape(4, N, N)
log("height", N, float(H.min()), float(H.max()))

scene = bpy.context.scene
for o in list(bpy.data.objects): bpy.data.objects.remove(o, do_unlink=True)
for c in (bpy.data.meshes, bpy.data.materials, bpy.data.images, bpy.data.curves, bpy.data.lights, bpy.data.cameras):
    for b in list(c):
        try: c.remove(b)
        except Exception: pass

# ---------- 小工具：節點名稱可能被介面語言翻譯，一律用型別與識別碼找 ----------
ALIAS = {"Fac": ["Fac", "Factor"], "Factor": ["Factor", "Fac"], "Result": ["Result", "Color"]}
def sock(socks, name, typ=None):
    for nm in ALIAS.get(name, [name]):
        for s in socks:
            if (s.name == nm or s.identifier == nm) and s.enabled and (typ is None or s.type == typ): return s
    for nm in ALIAS.get(name, [name]):
        for s in socks:
            if s.identifier.split("_")[0] == nm and (typ is None or s.type == typ): return s
    raise KeyError(f"{name} in {[(s.name, s.identifier, s.type) for s in socks]}")
class NT:
    def __init__(self, mat):
        mat.use_nodes = True; self.t = mat.node_tree; self.n = self.t.nodes; self.l = self.t.links; self.n.clear()
    def add(self, typ, **kw):
        n = self.n.new(typ)
        for k, v in kw.items(): setattr(n, k, v)
        return n
    def link(self, a, b): self.l.new(a, b)
    def set(self, s, v):
        if isinstance(v, (int, float, tuple, list)): s.default_value = v
        else: self.l.new(v, s)
    def math(self, op, a, b=0.0):
        m = self.add("ShaderNodeMath", operation=op); self.set(m.inputs[0], a); self.set(m.inputs[1], b); return m.outputs[0]
    def mr(self, v, a, b, c=0.0, d=1.0):
        m = self.add("ShaderNodeMapRange"); self.set(sock(m.inputs, "Value"), v)
        for nm, x in (("From Min", a), ("From Max", b), ("To Min", c), ("To Max", d)): sock(m.inputs, nm).default_value = x
        return sock(m.outputs, "Result")
    def mix(self, f, a, b, blend="MIX"):
        m = self.add("ShaderNodeMix", data_type="RGBA", blend_type=blend)
        self.set(sock(m.inputs, "Factor", "VALUE"), f); self.set(sock(m.inputs, "A", "RGBA"), a); self.set(sock(m.inputs, "B", "RGBA"), b)
        return sock(m.outputs, "Result", "RGBA")
    def noise(self, vec, scale, detail=6.0, rough=0.55):
        n = self.add("ShaderNodeTexNoise"); self.set(sock(n.inputs, "Vector"), vec)
        sock(n.inputs, "Scale").default_value = scale; sock(n.inputs, "Detail").default_value = detail; sock(n.inputs, "Roughness").default_value = rough
        return sock(n.outputs, "Fac")
    def voronoi(self, vec, scale, feature=None):
        n = self.add("ShaderNodeTexVoronoi");
        if feature: n.feature = feature
        self.set(sock(n.inputs, "Vector"), vec); sock(n.inputs, "Scale").default_value = scale; return n
    def bsdf(self):
        return self.add("ShaderNodeBsdfPrincipled")
    def output(self, surf, vol=None, disp=None):
        o = self.add("ShaderNodeOutputMaterial"); self.link(surf, sock(o.inputs, "Surface"))
        if vol: self.link(vol, sock(o.inputs, "Volume"))
        return o

def grid_mesh(name, Z, step=1, x0=-HALF, y0=HALF, cell=CELL, keep=None):
    """把高度格點轉成網格；keep 為布林陣列時只保留四角都為 True 的面。"""
    Z = Z[::step, ::step]; n = Z.shape[0]; c = cell * step
    ii, jj = np.meshgrid(np.arange(n), np.arange(n))
    verts = np.stack([x0 + ii.ravel() * c, y0 - jj.ravel() * c, Z.ravel()], 1).astype(np.float32)
    q = (jj[:-1, :-1] * n + ii[:-1, :-1]).ravel()
    faces = np.stack([q, q + n, q + n + 1, q + 1], 1)                       # 逆時針 → 法線朝上
    if keep is not None:
        k = keep[::step, ::step]; kq = (k[:-1, :-1] & k[1:, :-1] & k[1:, 1:] & k[:-1, 1:]).ravel(); faces = faces[kq]
        used = np.unique(faces); remap = np.full(len(verts), -1, np.int64); remap[used] = np.arange(len(used))
        verts = verts[used]; faces = remap[faces]
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(verts)); me.vertices.foreach_set("co", verts.ravel())
    me.loops.add(faces.size); me.loops.foreach_set("vertex_index", faces.astype(np.int32).ravel())
    me.polygons.add(len(faces)); me.polygons.foreach_set("loop_start", (np.arange(len(faces)) * 4).astype(np.int32))
    me.polygons.foreach_set("loop_total", np.full(len(faces), 4, np.int32))
    me.update(calc_edges=True); me.validate()
    me.polygons.foreach_set("use_smooth", np.ones(len(faces), bool))
    ob = bpy.data.objects.new(name, me); scene.collection.objects.link(ob); return ob, verts

# ---------- 地形 ----------
KEEP = lambda f, n: np.fromfile(os.path.join(BASE, f), np.uint8).reshape(n, n) > 0
terrain, tv = grid_mesh("Terrain", H)
VM = json.load(open(os.path.join(BASE, "v_meta.json"), encoding="utf8")); VN = VM["n"]; VHALF = VM["half"]; VC = VM["center"]; VCELL = 2 * VHALF / (VN - 1); SECTION = os.environ.get("SECTION") == "1"
rdv = lambda f, *s: np.fromfile(os.path.join(BASE, f), dtype="<f4").reshape(*s)
VH, VW, VMASK = rdv("v_height.f32" if SECTION else "sv_height.f32", VN, VN), rdv("v_water.f32", VN, VN), rdv("v_masks.f32", 7, VN, VN)
if SECTION:                                                  # 剖面模式：沿切面重新取樣，只留切面後方
    sec = VM["section"]; sd0 = np.array(sec["dir"]); sn0 = np.array([-sd0[1], sd0[0]]); sm0 = np.array(sec["mid"]); BN = 900; DEPTH = 66.0 * VM["k"]
    def resamp(a):
        ss_, tt_ = np.meshgrid(np.linspace(sec["s"][0], sec["s"][1], BN), np.linspace(DEPTH, 0, BN)); px_ = sm0[0] + sd0[0] * ss_ + sn0[0] * tt_ - VC[0]; py_ = sm0[1] + sd0[1] * ss_ + sn0[1] * tt_ - VC[1]
        fx = np.clip((px_ + VHALF) / VCELL, 0, VN - 2); fy = np.clip((VHALF - py_) / VCELL, 0, VN - 2); i = fx.astype(int); j = fy.astype(int); u = fx - i; v = fy - j
        return a[j, i] * (1 - u) * (1 - v) + a[j, i + 1] * u * (1 - v) + a[j + 1, i] * (1 - u) * v + a[j + 1, i + 1] * u * v
def tile(name, Z_, attrs):
    o, v_ = grid_mesh(name, Z_, x0=VC[0] - VHALF, y0=VC[1] + VHALF, cell=VCELL)
    if SECTION:
        ss_, tt_ = np.meshgrid(np.linspace(sec["s"][0], sec["s"][1], BN), np.linspace(DEPTH, 0, BN)); v_ = np.stack([ss_, tt_, Z_], 2).reshape(-1, 3).astype(np.float32); o.data.vertices.foreach_set("co", v_.ravel()); o.data.update()
    for k_, a_ in attrs: at_ = o.data.attributes.new(k_, "FLOAT", "POINT"); at_.data.foreach_set("value", a_.ravel().astype(np.float32))
    return o
rs_ = resamp if SECTION else (lambda a: a); VN_ = VN
if SECTION: N0_, = (N,)
volc = tile("Volcano", rs_(VH), [(k_, rs_(VMASK[i_])) for i_, k_ in enumerate(("farm", "city", "bare", "lava", "ash", "geo", "lavaold"))])
for n_, a_ in (("farm", FARM), ("city", CITY), ("marsh", MARSH)):
    at_ = terrain.data.attributes.new(n_, "FLOAT", "POINT"); at_.data.foreach_set("value", a_.ravel().astype(np.float32))
def trim(o, k):
    """刪掉不歸這塊管的頂點（重疊區、深處），屬性跟著保留。"""
    bm = bmesh.new(); bm.from_mesh(o.data); bm.verts.ensure_lookup_table(); kk_ = k.ravel(); bmesh.ops.delete(bm, geom=[v for v in bm.verts if not kk_[v.index]], context="VERTS"); bm.to_mesh(o.data); bm.free(); o.data.update()
if not SECTION: trim(terrain, KEEP("s_keep.u8", N)); trim(volc, KEEP("sv_keep.u8", VN))
log("terrain verts", len(tv), round(time.time() - T0, 1))
mat = bpy.data.materials.new("Terrain"); g = NT(mat)
tc = g.add("ShaderNodeTexCoord"); pos = sock(tc.outputs, "Object")
geo = g.add("ShaderNodeNewGeometry")
sepN = g.add("ShaderNodeSeparateXYZ"); g.link(sock(geo.outputs, "Normal"), sepN.inputs[0])
sepP = g.add("ShaderNodeSeparateXYZ"); g.link(pos, sepP.inputs[0])
z = sock(sepP.outputs, "Z"); slope = g.math("SUBTRACT", 1.0, sock(sepN.outputs, "Z"))
nbig = g.noise(pos, 0.04, 4); nmid = g.noise(pos, 0.35, 6); nfine = g.noise(pos, 3.0, 4)
var = g.math("ADD", g.math("MULTIPLY", nbig, 0.6), g.math("MULTIPLY", nmid, 0.4))
# 低地草地／農地 → 中海拔森林 → 高山草原與岩石
C = lambda r, gg, b: (r, gg, b, 1.0)
lowland = g.mix(g.mr(var, 0.35, 0.65), C(0.075, 0.15, 0.03), C(0.15, 0.21, 0.05))
forest_dark = g.mix(g.mr(nmid, 0.3, 0.7), C(0.012, 0.045, 0.012), C(0.03, 0.08, 0.02))
# 樹冠斑點
vor = g.voronoi(pos, 2.6); crown = g.mr(sock(vor.outputs, "Distance"), 0.05, 0.45)
forest = g.mix(crown, g.mix(0.6, forest_dark, C(0, 0, 0, ), "MULTIPLY"), forest_dark)
alpine = g.mix(g.mr(nmid, 0.3, 0.7), C(0.10, 0.13, 0.05), C(0.16, 0.15, 0.08))
fz = g.mr(g.math("ADD", z, g.math("MULTIPLY", nmid, 6.0)), 3.5, 6.5)
az = g.mr(g.math("ADD", z, g.math("MULTIPLY", nmid, 5.0)), 26.0, 32.0)
col = g.mix(fz, lowland, forest); col = g.mix(az, col, alpine)
# 岩石：陡坡（層理＋裂隙）
wave = g.add("ShaderNodeTexWave", wave_type="BANDS", bands_direction="Z"); g.set(sock(wave.inputs, "Vector"), pos)
sock(wave.inputs, "Scale").default_value = 0.9; sock(wave.inputs, "Distortion").default_value = 3.0; sock(wave.inputs, "Detail").default_value = 3.0
cr = g.mr(g.noise(pos, 1.4, 8, 0.7), 0.35, 0.65)
rock = g.mix(sock(wave.outputs, "Fac"), C(0.10, 0.09, 0.075), C(0.20, 0.18, 0.15)); rock = g.mix(cr, C(0.06, 0.055, 0.05), rock)
rmask = g.mr(g.math("ADD", slope, g.math("MULTIPLY", nmid, 0.12)), 0.45, 0.65)
col = g.mix(rmask, col, rock)
# 農地：大小不一的田塊、田埂，水稻／黃熟／翻土／灌水四種狀態
def attr(n_): a_ = g.add("ShaderNodeAttribute"); a_.attribute_name = n_; return sock(a_.outputs, "Fac")
mp = g.add("ShaderNodeMapping"); g.link(pos, sock(mp.inputs, "Vector")); sock(mp.inputs, "Rotation").default_value = (0, 0, .35); sock(mp.inputs, "Scale").default_value = (.34, .62, 0)
warp = g.add("ShaderNodeVectorMath", operation="ADD"); wn_ = g.add("ShaderNodeTexNoise"); g.link(pos, sock(wn_.inputs, "Vector")); sock(wn_.inputs, "Scale").default_value = .05; g.link(sock(mp.outputs, "Vector"), warp.inputs[0]); wm = g.add("ShaderNodeVectorMath", operation="SCALE"); g.link(sock(wn_.outputs, "Color"), wm.inputs[0]); sock(wm.inputs, "Scale").default_value = 3.0; g.link(wm.outputs[0], warp.inputs[1])
def vor2(feat): v_ = g.add("ShaderNodeTexVoronoi", feature=feat, voronoi_dimensions="2D"); g.link(warp.outputs[0], sock(v_.inputs, "Vector")); sock(v_.inputs, "Scale").default_value = 1.0; sock(v_.inputs, "Randomness").default_value = .55; return v_
cellc = g.add("ShaderNodeSeparateColor"); g.link(sock(vor2("F1").outputs, "Color"), cellc.inputs[0]); rv = cellc.outputs[0]
ramp = g.add("ShaderNodeValToRGB"); ramp.color_ramp.interpolation = "CONSTANT"; el = ramp.color_ramp.elements; el[0].color = C(.085, .17, .02); el[1].position = .3; el[1].color = C(.13, .21, .03)
for p_, c_ in ((.52, C(.27, .22, .05)), (.68, C(.06, .13, .025)), (.8, C(.15, .095, .05)), (.9, C(.07, .12, .11))): e_ = el.new(p_); e_.color = c_
g.link(rv, sock(ramp.inputs, "Fac")); edge = g.mr(sock(vor2("DISTANCE_TO_EDGE").outputs, "Distance"), .02, .045)
field = g.mix(edge, C(.10, .12, .05), sock(ramp.outputs, "Color")); field = g.mix(g.mr(nfine, .3, .7), g.mix(.75, field, C(.6, .6, .6), "MULTIPLY"), field)
col = g.mix(g.mr(attr("farm"), .35, .6), col, field); col = g.mix(g.mr(attr("city"), .1, .4), col, g.mix(nmid, C(.13, .13, .12), C(.20, .19, .17)))
# 沙灘與河岸濕沙、海底
sand = g.mix(nfine, C(0.40, 0.34, 0.22), C(0.50, 0.44, 0.30))
mg_ = g.math("MULTIPLY", attr("marsh"), g.mr(g.math("ADD", z, g.math("MULTIPLY", nmid, .25)), .30, .42))
beach = g.math("MULTIPLY", g.math("MULTIPLY", g.mr(z, 1.3, 0.5), g.mr(slope, 0.25, 0.1)), g.math("SUBTRACT", 1.0, mg_))
mcol = g.mix(g.mr(g.noise(pos, .22, 5), .42, .6), C(.20, .17, .045), C(.075, .115, .03)); mcol = g.mix(g.mr(nfine, .3, .7), g.mix(.6, mcol, C(.55, .55, .55), "MULTIPLY"), mcol); col = g.mix(mg_, col, mcol)
col = g.mix(beach, col, sand)
seabed = g.mix(g.mr(z, -0.3, -6.0), C(0.16, 0.15, 0.09), C(0.015, 0.04, 0.05))
col = g.mix(g.mr(z, 0.05, -0.3), col, seabed)
# 火山地表：黑色熔岩、紅褐火山灰、地熱區的硫磺
lv = g.math("ADD", attr("lava"), g.math("MULTIPLY", g.math("SUBTRACT", g.noise(pos, 1.1, 6, .65), .5), .7)); ln = g.noise(pos, 2.2, 8, .7); col = g.mix(g.math("MULTIPLY", attr("ash"), g.mr(z, 6, 9)), col, g.mix(g.mr(ln, .35, .65), C(.055, .035, .028), C(.15, .085, .055)))
col = g.mix(g.mr(attr("geo"), .15, .45), col, g.mix(g.mr(ln, .4, .6), C(.42, .38, .28), C(.50, .40, .07))); lb = g.noise(pos, .35, 5); wl = g.add("ShaderNodeTexWave", wave_type="BANDS"); g.set(sock(wl.inputs, "Vector"), pos); sock(wl.inputs, "Scale").default_value = .7; sock(wl.inputs, "Distortion").default_value = 14.0; sock(wl.inputs, "Detail").default_value = 4.0
ov = g.mr(g.math("ADD", attr("lavaold"), g.math("MULTIPLY", g.math("SUBTRACT", ln, .5), .8)), .35, .6)
oldc = g.mix(g.mr(ln, .35, .65), C(.060, .050, .038), C(.115, .095, .066)); oldc = g.mix(g.mr(g.noise(pos, 1.3, 6, .7), .48, .58), oldc, C(.085, .115, .035)); col = g.mix(ov, col, oldc)      # 舊熔岩：褐色，長出草和地衣
fresh = g.mix(g.mr(lb, .38, .62), C(.006, .006, .006), C(.017, .015, .014)); fresh = g.mix(g.math("MULTIPLY", sock(wl.outputs, "Fac"), .35), fresh, C(.030, .027, .025)); fresh = g.mix(g.mr(ln, .58, .72), fresh, C(.032, .018, .012))
col = g.mix(g.math("MULTIPLY", g.mr(lv, .35, .6), g.mr(z, -.5, .1)), col, fresh)
bump = g.add("ShaderNodeBump"); sock(bump.inputs, "Strength").default_value = 0.6; sock(bump.inputs, "Distance").default_value = 0.08
g.set(sock(bump.inputs, "Height"), g.math("ADD", g.math("MULTIPLY", nfine, 0.4), g.math("MULTIPLY", rmask, cr)))
b = g.bsdf(); g.link(col, sock(b.inputs, "Base Color")); g.link(sock(bump.outputs, "Normal"), sock(b.inputs, "Normal"))
lvb = g.mr(lv, .35, .6); g.link(g.mr(lvb, 0, 1, .5, .06), sock(b.inputs, "Specular IOR Level")); crack = g.voronoi(pos, 3.2, "DISTANCE_TO_EDGE"); b2 = g.add("ShaderNodeBump"); g.link(g.math("MULTIPLY", lvb, .9), sock(b2.inputs, "Strength")); sock(b2.inputs, "Distance").default_value = .22
g.set(sock(b2.inputs, "Height"), g.math("ADD", g.noise(pos, 3.5, 9, .75), g.mr(sock(crack.outputs, "Distance"), 0, .12))); g.link(sock(bump.outputs, "Normal"), sock(b2.inputs, "Normal")); g.link(sock(b2.outputs, "Normal"), sock(b.inputs, "Normal")); sock(b.inputs, "Roughness").default_value = 0.9
g.output(sock(b.outputs, "BSDF"))
terrain.data.materials.append(mat); volc.data.materials.append(mat)

# ---------- 水面：直接用 gen.py 算好的水面高度 ----------
TIMES = []                                                   # (節點輸入, 每秒變化量)：算動畫時逐格更新
def tval(w, rate):
    v = w.add("ShaderNodeValue"); v.outputs[0].default_value = 0; TIMES.append((v.outputs[0], rate)); return v.outputs[0]
def water_mat(name, tint, dens, rough=.03, bump=.08, scale=1.2, river=False):
    m = bpy.data.materials.new(name); w = NT(m); bb = w.bsdf()
    sock(bb.inputs, "Base Color").default_value = (.9, .97, 1, 1); sock(bb.inputs, "Roughness").default_value = rough; sock(bb.inputs, "IOR").default_value = 1.333
    sock(bb.inputs, "Transmission Weight").default_value = 1.0
    tc2 = w.add("ShaderNodeTexCoord"); bmp = w.add("ShaderNodeBump"); sock(bmp.inputs, "Strength").default_value = bump
    nz = w.add("ShaderNodeTexNoise", noise_dimensions="4D"); w.link(sock(tc2.outputs, "Object"), sock(nz.inputs, "Vector")); sock(nz.inputs, "Scale").default_value = scale; sock(nz.inputs, "Detail").default_value = 4; w.link(tval(w, .8 if river else .3), sock(nz.inputs, "W")); nf_ = sock(nz.outputs, "Fac")
    w.link(nf_, sock(bmp.inputs, "Height")); w.link(sock(bmp.outputs, "Normal"), sock(bb.inputs, "Normal")); surf = sock(bb.outputs, "BSDF")
    if river:                                                 # 坡度陡的河段翻白水
        at = w.add("ShaderNodeAttribute"); at.attribute_name = "rapid"; n2 = w.add("ShaderNodeTexNoise", noise_dimensions="4D"); w.link(sock(tc2.outputs, "Object"), sock(n2.inputs, "Vector")); sock(n2.inputs, "Scale").default_value = 3.2; sock(n2.inputs, "Detail").default_value = 6; sock(n2.inputs, "Roughness").default_value = .7; w.link(tval(w, 1.6), sock(n2.inputs, "W"))
        f_ = w.math("MULTIPLY", w.mr(w.math("ADD", sock(n2.outputs, "Fac"), w.math("MULTIPLY", sock(at.outputs, "Fac"), .22)), .60, .74), w.mr(sock(at.outputs, "Fac"), .05, .7, 0, .75)); fo = w.add("ShaderNodeBsdfDiffuse"); sock(fo.inputs, "Color").default_value = (.8, .85, .85, 1)
        mx = w.add("ShaderNodeMixShader"); w.link(f_, mx.inputs[0]); w.link(surf, mx.inputs[1]); w.link(fo.outputs[0], mx.inputs[2]); surf = mx.outputs[0]
    vol = w.add("ShaderNodeVolumeAbsorption"); sock(vol.inputs, "Color").default_value = (*tint, 1); sock(vol.inputs, "Density").default_value = dens
    w.output(surf, sock(vol.outputs, "Volume")); return m
bpy.ops.mesh.primitive_cube_add(size=1, location=(15000, 0, -11)); sea = bpy.context.active_object; sea.name = "Sea"; sea.scale = (80000, 80000, 22)
def sea_mat():
    """會動的海：外海湧浪（順著風向）→ 靠岸轉成平行海岸的碎浪；迎浪面強、潟湖與背風面弱。"""
    wm_ = json.load(open(os.path.join(BASE, "wave.json"))); w_, h_ = wm_["w"], wm_["h"]; a = np.fromfile(os.path.join(BASE, "wave.f32"), "<f4").reshape(h_, w_, 3)[::-1]
    im = bpy.data.images.new("WaveMap", w_, h_, float_buffer=True, is_data=True); im.pixels.foreach_set(np.concatenate([a, np.ones((h_, w_, 1), np.float32)], 2).astype(np.float32).ravel()); im.update(); im.pack()
    m = bpy.data.materials.new("Sea"); w = NT(m); ge = w.add("ShaderNodeNewGeometry"); P_ = sock(ge.outputs, "Position"); M_ = w.math
    mp = w.add("ShaderNodeMapping"); w.link(P_, sock(mp.inputs, "Vector")); c_ = wm_["cell"]; sock(mp.inputs, "Scale").default_value = (1 / (w_ * c_), 1 / (h_ * c_), 1); sock(mp.inputs, "Location").default_value = (-(wm_["x0"] - c_ / 2) / (w_ * c_), -(wm_["y1"] + c_ / 2 - h_ * c_) / (h_ * c_), 0)
    it = w.add("ShaderNodeTexImage", interpolation="Cubic", extension="EXTEND"); it.image = im; w.link(sock(mp.outputs, "Vector"), sock(it.inputs, "Vector")); sp = w.add("ShaderNodeSeparateColor"); w.link(it.outputs[0], sp.inputs[0]); d = M_("MULTIPLY", sp.outputs[0], 24.0); ex = sp.outputs[1]
    def n4(scale, det, rate, stretch=1.0, rough=.55):        # 隨時間變化的雜訊；stretch>1 會沿波峰方向拉長
        mm = w.add("ShaderNodeMapping"); mm.vector_type = "TEXTURE"; w.link(P_, sock(mm.inputs, "Vector")); sock(mm.inputs, "Rotation").default_value = (0, 0, wm_["wind"]); sock(mm.inputs, "Scale").default_value = (1, stretch, 1)
        n = w.add("ShaderNodeTexNoise", noise_dimensions="4D"); w.link(sock(mm.outputs, "Vector"), sock(n.inputs, "Vector")); sock(n.inputs, "Scale").default_value = scale; sock(n.inputs, "Detail").default_value = det; sock(n.inputs, "Roughness").default_value = rough; w.link(tval(w, rate), sock(n.inputs, "W")); return sock(n.outputs, "Fac")
    big = n4(.055, 2, .05); mid = n4(.62, 3, .30, 2.4); chop = n4(2.7, 5, .8, 1.8, .6); fine = n4(9.0, 4, 1.3)
    sx = w.add("ShaderNodeSeparateXYZ"); w.link(P_, sx.inputs[0]); al = M_("ADD", M_("MULTIPLY", sx.outputs[0], math.cos(wm_["wind"])), M_("MULTIPLY", sx.outputs[1], math.sin(wm_["wind"])))
    warp = M_("ADD", M_("MULTIPLY", big, 17.0), M_("MULTIPLY", mid, 2.2))
    swell = M_("SINE", M_("ADD", M_("MULTIPLY", M_("ADD", al, warp), 2 * math.pi / 2.5), tval(w, 2 * math.pi / 2.0)))                   # 往西南前進
    pr = M_("ADD", M_("DIVIDE", M_("ADD", d, M_("ADD", M_("MULTIPLY", n4(.11, 3, .02), 9.0), M_("MULTIPLY", mid, 1.5))), 1.75), tval(w, 1 / 3.2)); ph = M_("SUBTRACT", 1.0, M_("FRACT", pr))      # 1＝浪頭（朝岸一側陡），往外海漸弱＝拖在後面的泡沫
    vn = w.add("ShaderNodeTexNoise", noise_dimensions="4D"); w.link(P_, sock(vn.inputs, "Vector")); sock(vn.inputs, "Scale").default_value = .16; sock(vn.inputs, "Detail").default_value = 2; w.link(M_("MULTIPLY", M_("FLOOR", pr), 7.31), sock(vn.inputs, "W")); each = w.mr(sock(vn.outputs, "Fac"), .44, .60)      # 每一道浪在不同地方碎，強弱不一      # 碎浪：沿離岸距離一道道往岸上推
    near = w.mr(d, 7.5, 1.5); calm = M_("ADD", M_("MULTIPLY", ex, .88), .12); deepw = w.mr(d, 3, 14)
    surf = M_("MULTIPLY", M_("POWER", ph, 5.0), M_("ADD", .35, each))
    hgt = M_("ADD", M_("MULTIPLY", M_("MULTIPLY", swell, .085), M_("MULTIPLY", deepw, calm)), M_("ADD", M_("MULTIPLY", mid, M_("MULTIPLY", calm, .48)), M_("ADD", M_("MULTIPLY", chop, M_("MULTIPLY", calm, .20)), M_("ADD", M_("MULTIPLY", fine, .03), M_("MULTIPLY", M_("MULTIPLY", surf, near), M_("MULTIPLY", ex, .28))))))
    lp = w.add("ShaderNodeCameraData"); far = w.mr(sock(lp.outputs, "View Distance"), 60, 700); bmp = w.add("ShaderNodeBump"); w.link(w.mr(far, 0, 1, .62, .12), sock(bmp.inputs, "Strength")); sock(bmp.inputs, "Distance").default_value = .8; w.link(hgt, sock(bmp.inputs, "Height"))
    # 白沫：最後一道拍岸浪、後面幾道碎浪、退去時的網狀泡沫、外海白浪花
    lace = n4(2.4, 6, .35, 1, .68); brk = each
    edge = M_("MULTIPLY", w.mr(M_("ADD", d, M_("MULTIPLY", M_("SUBTRACT", lace, .5), 1.6)), .75, .15), w.mr(ex, 0, .5, .25, 1))
    lines = M_("MULTIPLY", M_("MULTIPLY", w.mr(ph, .40, .98), w.mr(M_("ADD", lace, M_("MULTIPLY", ph, .34)), .60, .86)), M_("MULTIPLY", M_("MULTIPLY", w.mr(d, 5.6, 1.8), brk), w.mr(ex, .15, .7)))
    trail = M_("MULTIPLY", M_("MULTIPLY", w.mr(lace, .58, .72), w.mr(d, 3.2, .3)), M_("MULTIPLY", ex, .45))
    caps = M_("MULTIPLY", w.mr(lace, .44, .60), M_("MULTIPLY", M_("MULTIPLY", w.mr(M_("ADD", M_("MULTIPLY", chop, .55), M_("ADD", M_("MULTIPLY", mid, .45), M_("MULTIPLY", swell, .035))), .602, .640), deepw), M_("MULTIPLY", w.mr(ex, .45, .95), M_("MULTIPLY", w.mr(far, .0, .45, .85, .12), w.mr(n4(.045, 3, .03), .42, .60)))))
    foam = M_("MINIMUM", M_("ADD", M_("MAXIMUM", edge, lines), M_("ADD", trail, caps)), .93)
    gl = w.bsdf(); sock(gl.inputs, "Base Color").default_value = (.9, .97, 1, 1); w.link(w.mr(far, 0, 1, .05, .22), sock(gl.inputs, "Roughness")); sock(gl.inputs, "IOR").default_value = 1.333; sock(gl.inputs, "Transmission Weight").default_value = 1.0; w.link(sock(bmp.outputs, "Normal"), sock(gl.inputs, "Normal"))
    fo = w.add("ShaderNodeBsdfDiffuse"); sock(fo.inputs, "Color").default_value = (.82, .86, .86, 1); mx = w.add("ShaderNodeMixShader"); w.link(foam, mx.inputs[0]); w.link(sock(gl.outputs, "BSDF"), mx.inputs[1]); w.link(fo.outputs[0], mx.inputs[2])
    vol = w.add("ShaderNodeVolumeAbsorption"); sock(vol.inputs, "Color").default_value = (.03, .42, .55, 1); sock(vol.inputs, "Density").default_value = .5; w.output(mx.outputs[0], sock(vol.outputs, "Volume")); return m
sea.data.materials.append(water_mat("Sea", (.03, .42, .55), .5, .05, .12, .5) if SECTION else sea_mat())
if SECTION:
    sea.scale = (sec["s"][1] - sec["s"][0] - .02, DEPTH - .02, 17.4 * VM["k"]); sea.location = (0, DEPTH / 2, -8.7 * VM["k"])
if not SECTION:
    me = bpy.data.meshes.new("SeaFloor"); me.from_pydata([(-40000, -40000, -16.75), (40000, -40000, -16.75), (40000, 40000, -16.75), (-40000, 40000, -16.75)], [], [(0, 1, 2, 3)]); o_ = bpy.data.objects.new("SeaFloor", me); o_.location.x = 15000 * (not SECTION); scene.collection.objects.link(o_); me.materials.append(mat)
DAM = meta["dam"]; FRESH = water_mat("Fresh", (.12, .42, .38), .9, .04, .22, 2.2, True); RESM = water_mat("ReservoirWater", (.06, .40, .40), .45, .02, .03, 1.5)
isres = np.abs(WAT - DAM["level"]) < 1e-3
def ndi_dil(k):                                               # 往外擴一格，讓相鄰兩段共用邊
    q = k.copy(); q[1:] |= k[:-1]; q[:-1] |= k[1:]; r_ = q.copy(); r_[:, 1:] |= q[:, :-1]; r_[:, :-1] |= q[:, 1:]; return r_
RAP = np.fromfile(os.path.join(BASE, "s_rapid.f32"), "<f4").reshape(N, N)
THK = np.fromfile(os.path.join(BASE, "s_thick.f32"), "<f4").reshape(N, N)
def sheet(nm, k, m, th, rim):
    o, v_ = grid_mesh(nm, np.where(k, WAT, 0), keep=k); o.data.materials.append(m)
    at_ = o.data.attributes.new("rapid", "FLOAT", "POINT"); at_.data.foreach_set("value", RAP[((HALF - v_[:, 1]) / CELL).round().astype(int), ((v_[:, 0] + HALF) / CELL).round().astype(int)].astype(np.float32)); sd = o.modifiers.new("t", "SOLIDIFY"); sd.thickness = th; sd.offset = -1; sd.use_rim = rim
RK_ = (WAT > -50) & (WAT > H - 1.2) & ~isres; NB = 8          # 河口分成幾段，越近海顏色越淡；沒有側壁，所以接海的地方看不到邊
for b_ in range(NB + 1):
    k = RK_ & (THK >= b_ / NB) & (THK < (b_ + 1) / NB) ; k = k | (RK_ & ndi_dil(k)) & (THK >= b_ / NB)
    if k.sum() > 4: sheet(f"Rivers{b_}", k, FRESH if b_ == NB else water_mat(f"Mouth{b_}", tuple(a + (c_ - a) * b_ / NB for a, c_ in zip((.03, .42, .55), (.12, .42, .38))), .9 * (b_ + .15) / NB, .04, .22, 2.2, True), 1.5, False)
sheet("Reservoir", isres & (WAT > H - 1.5), RESM, 7, True)
k = VW > 0; kk = k | np.roll(k, 2, 0) | np.roll(k, -2, 0) | np.roll(k, 2, 1) | np.roll(k, -2, 1)
if SECTION:
    ss_, tt_ = np.meshgrid(np.linspace(-9, 9, 120) * VM['k'], np.linspace(.02, 9, 60)[::-1] * VM['k']); hh_ = np.full(ss_.shape, VM["lake"]); V_ = np.stack([ss_ + sec["so"], tt_, hh_], 2).reshape(-1, 3); m_ = (ss_ ** 2 + tt_ ** 2 < 82 * VM['k'] ** 2)
    F_ = [(r * 120 + c, r * 120 + 120 + c, r * 120 + 121 + c, r * 120 + c + 1) for r in range(59) for c in range(119) if m_[r, c]]; me = bpy.data.meshes.new("Crater"); me.from_pydata([tuple(map(float, v)) for v in V_], [], F_); lk_ = bpy.data.objects.new("CraterLake", me); scene.collection.objects.link(lk_)
else: lk_, _ = grid_mesh("CraterLake", np.where(kk, VM["lake"], 0), x0=VC[0] - VHALF, y0=VC[1] + VHALF, cell=VCELL, keep=kk)
lk_.data.materials.append(RESM); sd = lk_.modifiers.new("t", "SOLIDIFY"); sd.thickness = 3; sd.offset = -1
if SECTION:                                                  # 切面：把 gen_volcano.py 算好的內部構造貼上去
    tp = np.array(sec["top"]); n_ = len(tp); sx_ = np.linspace(sec["s"][0], sec["s"][1], n_); zb, zt = sec["z"]; V_ = [(a, 0, t) for a, t in zip(sx_, tp)] + [(a, 0, zb) for a in sx_]; F_ = [(i, i + n_, i + n_ + 1, i + 1) for i in range(n_ - 1)]
    me = bpy.data.meshes.new("Section"); me.from_pydata([tuple(map(float, v)) for v in V_], [], F_); uv_ = me.uv_layers.new(name="UVMap")
    for lp in me.loops: v = V_[lp.vertex_index]; uv_.data[lp.index].uv = ((v[0] - sx_[0]) / (sx_[-1] - sx_[0]), (v[2] - zb) / (zt - zb))
    so_ = bpy.data.objects.new("Section", me); scene.collection.objects.link(so_); m = bpy.data.materials.new("SectionMat"); g_ = NT(m); im_ = g_.add("ShaderNodeTexImage"); im_.image = bpy.data.images.load(os.path.join(BASE, "section.png")); bb = g_.bsdf(); g_.link(im_.outputs[0], sock(bb.inputs, "Base Color")); sock(bb.inputs, "Roughness").default_value = .95
    g_.link(im_.outputs[0], sock(bb.inputs, "Emission Color")); sc_ = g_.add("ShaderNodeSeparateColor"); g_.link(im_.outputs[0], sc_.inputs[0]); g_.link(g_.mr(g_.math("SUBTRACT", sc_.outputs[0], sc_.outputs[2]), .45, .75, .05, .75), sock(bb.inputs, "Emission Strength")); g_.output(sock(bb.outputs, "BSDF")); me.materials.append(m)
def sampleH(x, y):
    fx = np.clip((np.asarray(x) + HALF) / CELL, 0, N - 2); fy = np.clip((HALF - np.asarray(y)) / CELL, 0, N - 2); i = fx.astype(int); j = fy.astype(int); u = fx - i; v = fy - j
    return H[j, i] * (1 - u) * (1 - v) + H[j, i + 1] * u * (1 - v) + H[j + 1, i] * (1 - u) * v + H[j + 1, i + 1] * u * v

# ---------- 材質與零件 ----------
def flat_mat(name, c, rough=.85, noise=0.0, scale=3.0):
    m = bpy.data.materials.new(name); g = NT(m); b = g.bsdf(); sock(b.inputs, "Roughness").default_value = rough
    if noise:
        t = g.add("ShaderNodeTexCoord"); k = g.noise(sock(t.outputs, "Object"), scale, 5); g.link(g.mix(g.mr(k, .3, .7), (*[x * (1 - noise) for x in c], 1), (*[min(1, x * (1 + noise)) for x in c], 1)), sock(b.inputs, "Base Color"))
    else: sock(b.inputs, "Base Color").default_value = (*c, 1)
    g.output(sock(b.outputs, "BSDF")); return m
def tree_mat(name, a, b2):                                    # 每棵樹顏色略有不同
    m = bpy.data.materials.new(name); g = NT(m); b = g.bsdf(); oi = g.add("ShaderNodeObjectInfo"); g.link(g.mix(sock(oi.outputs, "Random"), (*a, 1), (*b2, 1)), sock(b.inputs, "Base Color"))
    sock(b.inputs, "Roughness").default_value = .9; g.output(sock(b.outputs, "BSDF")); return m
def mesh_obj(name, verts, faces, mats, idx=None, coll=None, smooth=False):
    me = bpy.data.meshes.new(name); me.from_pydata([tuple(map(float, v)) for v in verts], [], faces)
    for m in mats: me.materials.append(m)
    if idx is not None: me.polygons.foreach_set("material_index", np.array(idx, np.int32))
    if smooth: me.polygons.foreach_set("use_smooth", np.ones(len(faces), bool))
    me.update(); o = bpy.data.objects.new(name, me); (coll or scene.collection).objects.link(o); return o
def parts_coll(name):
    c = bpy.data.collections.new(name); scene.collection.children.link(c); c.hide_render = False; return c
rng = np.random.default_rng(5)

# 壩：重力式混凝土壩，斜的下游面、溢洪道、閘門墩、壩頂道路
fl = np.array(DAM["dir"]); sd_ = np.array([-fl[1], fl[0]]); D0 = np.array(DAM["xy"]); crest = DAM["level"] + .9
def span(s):
    for t in np.arange(.5, 30, .2):
        p = D0 + sd_ * t * s
        if sampleH(*p) > crest + .2: return t + .8
    return 20.
LA, LB = span(1), span(-1); conc = flat_mat("Concrete", (.36, .35, .32), .8, .22, 1.6); road = flat_mat("Asphalt", (.05, .05, .055), .9); gate = flat_mat("Gate", (.16, .05, .03), .5)
def slab(name, t0, t1, prof, mat):
    V, F = [], []; n = len(prof)
    ts = np.linspace(t0, t1, max(2, int((t1 - t0) / .6)))
    for t in ts:
        for o, z in prof: p = D0 + sd_ * t + fl * o; V.append((p[0], p[1], z))
    for i in range(len(ts) - 1):
        for j in range(n): a, b = i * n + j, i * n + (j + 1) % n; F.append((a, b, b + n, a + n))
    F += [tuple(range(n))[::-1], tuple(range(len(V) - n, len(V)))]; return mesh_obj(name, V, F, [mat])
z0 = DAM["bed"] - 2.5; sp = min(2.6, LA * .45)
body_ = lambda top: [(-.55, z0), (-.55, top), (.5, top), (.5, top - .6), ((top - z0) * .5 + .5, z0)]
slab("DamL", sp, LA, body_(crest), conc); slab("DamR", -LB, -sp, body_(crest), conc); slab("Spillway", -sp, sp, body_(DAM["level"] - .35), conc)
for i in range(5): t = -sp + i * 2 * sp / 4; slab(f"Pier{i}", t - .13, t + .13, [(-.75, z0), (-.75, crest), (1.1, crest), (1.7, crest - 1.6), (1.1, z0)], conc)
for i in range(4): t = -sp + (i + .5) * 2 * sp / 4; slab(f"Gate{i}", t - sp / 4 + .13, t + sp / 4 - .13, [(-.3, DAM["level"] - .5), (-.3, DAM["level"] + .25), (-.2, DAM["level"] + .25), (-.2, DAM["level"] - .5)], gate)
slab("DamRoad", -LB, LA, [(-.42, crest), (-.42, crest + .05), (.42, crest + .05), (.42, crest)], road)
for o in (-.5, .44): slab("Parapet", -LB, LA, [(o, crest), (o, crest + .22), (o + .07, crest + .22), (o + .07, crest)], conc)
log("dam", round(LA + LB, 1))

# ---------- 樹：闊葉、針葉、灌叢，各三種變化 ----------
import bmesh
def blob(r, c, seed, sub=2, sq=.85):
    bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=1); q = np.random.default_rng(seed); ph = q.random((4, 3)) * 6; V = []
    for v in bm.verts:
        p = np.array(v.co); k = 1 + .16 * sum(np.sin(p @ (q_ * 2 - 6) * .9 + q_[0]) for q_ in ph) / 2; V.append(np.array(c) + p * r * k * (1, 1, sq))
    F = [tuple(x.index for x in f.verts) for f in bm.faces]; bm.free(); return V, F
def join(ps):
    V, F, I = [], [], []
    for (v, f), m in ps: n = len(V); V += list(v); F += [tuple(i + n for i in t) for t in f]; I += [m] * len(f)
    return V, F, I
def cyl(r0, r1, z0, z1, n=6, c=(0, 0)):
    a = np.linspace(0, 2 * np.pi, n, endpoint=False); V = [(c[0] + r0 * np.cos(t), c[1] + r0 * np.sin(t), z0) for t in a] + [(c[0] + r1 * np.cos(t), c[1] + r1 * np.sin(t), z1) for t in a]
    return V, [(i, (i + 1) % n, (i + 1) % n + n, i + n) for i in range(n)] + [tuple(range(n, 2 * n))]
bark = flat_mat("Bark", (.05, .03, .02)); leaf = tree_mat("Leaf", (.014, .046, .010), (.060, .100, .018)); needle = tree_mat("Needle", (.010, .036, .016), (.028, .065, .024))
TB, TC_ = parts_coll("Broadleaf"), parts_coll("Conifer")
for k in range(3):
    q = np.random.default_rng(k + 3); ps = [(cyl(.06, .04, -.1, .5), 0), (blob(.36, (0, 0, .72), k), 1)]
    for j in range(4): a = j * 1.57 + q.random(); ps.append((blob(.2 + .08 * q.random(), (.24 * np.cos(a), .24 * np.sin(a), .56 + .22 * q.random()), k * 9 + j, 1), 1))
    V, F, I = join(ps); mesh_obj(f"broad{k}", V, F, [bark, leaf], I, TB, True)
    ps = [(cyl(.05, .03, -.1, .4), 0)]; n = 9
    for j in range(5):                                         # 一層層下垂、邊緣不規則的枝葉
        z = .22 + j * .24; r = (.36 - j * .062) * (.9 + .2 * q.random()); a = np.linspace(0, 2 * np.pi, n, endpoint=False) + q.random() * 3; rr = r * (.72 + .5 * q.random(n))
        ps.append((([(rr[i] * np.cos(a[i]), rr[i] * np.sin(a[i]), z - .07 * q.random()) for i in range(n)] + [(0, 0, z + .42)], [(i, (i + 1) % n, n) for i in range(n)]), 1))
    V, F, I = join(ps); mesh_obj(f"conif{k}", V, F, [bark, needle], I, TC_)

def scatter(name, pts, scale, rot, coll):
    """把 coll 裡的零件隨機擺到 pts（幾何節點 instancing，只存一份模型）。"""
    me = bpy.data.meshes.new(name); me.vertices.add(len(pts)); me.vertices.foreach_set("co", np.asarray(pts, np.float32).ravel())
    for n_, d in (("sc", scale), ("rz", rot)): at_ = me.attributes.new(n_, "FLOAT", "POINT"); at_.data.foreach_set("value", np.asarray(d, np.float32))
    o = bpy.data.objects.new(name, me); scene.collection.objects.link(o)
    t = bpy.data.node_groups.new(name, "GeometryNodeTree"); t.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry"); t.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    nn = t.nodes.new; a, b, ip, ci = nn("NodeGroupInput"), nn("NodeGroupOutput"), nn("GeometryNodeInstanceOnPoints"), nn("GeometryNodeCollectionInfo")
    ci.inputs[0].default_value = coll; ci.inputs[1].default_value = True; ci.inputs[2].default_value = True
    def attr(n_): x = nn("GeometryNodeInputNamedAttribute"); x.data_type = "FLOAT"; x.inputs[0].default_value = n_; return x.outputs[0]
    ri = nn("FunctionNodeRandomValue"); ri.data_type = "INT"; cx = nn("ShaderNodeCombineXYZ"); L = t.links.new
    sk = lambda n_, s: next(x for x in n_ if x.identifier == s or x.name == s)
    [setattr(x, "default_value", v) for x, v in zip([x for x in ri.inputs if x.type == "INT" and x.enabled][:2], (0, 99))]
    L(a.outputs[0], sk(ip.inputs, "Points")); L(ci.outputs[0], sk(ip.inputs, "Instance")); sk(ip.inputs, "Pick Instance").default_value = True
    L([x for x in ri.outputs if x.type == "INT" and x.enabled][0], sk(ip.inputs, "Instance Index")); L(attr("rz"), cx.inputs[2]); L(cx.outputs[0], sk(ip.inputs, "Rotation")); L(attr("sc"), sk(ip.inputs, "Scale")); L(ip.outputs[0], b.inputs[0])
    o.modifiers.new("gn", "NODES").node_group = t; return o
for c in (TB, TC_): bpy.context.view_layer.layer_collection.children[c.name].exclude = True
def slope_of(a, c): gy, gx = np.gradient(a, c); return np.degrees(np.arctan(np.hypot(gx, gy)))
G = slope_of(H, CELL); VG = slope_of(VH, VCELL)
def idx(x, y): return np.clip(((HALF - y) / CELL).round().astype(int), 0, N - 1), np.clip(((x + HALF) / CELL).round().astype(int), 0, N - 1)
def vidx(x, y): return np.clip(((VC[1] + VHALF - y) / VCELL).round().astype(int), 0, VN - 1), np.clip(((x - VC[0] + VHALF) / VCELL).round().astype(int), 0, VN - 1)
def cand(step, half=HALF, c=(0, 0)):
    g = np.arange(-half, half, step); x, y = np.meshgrid(g, g); x = x.ravel() + rng.uniform(-.5, .5, x.size) * step; y = y.ravel() + rng.uniform(-.5, .5, y.size) * step; return x + c[0], y + c[1]
clump = lambda x, y: .5 + .25 * (np.sin(x * .21 + 1.3 * np.sin(y * .13)) + np.sin(y * .27 + 1.7 * np.sin(x * .11)))
def local(pts):                                              # 剖面模式：世界座標 → (沿切面, 切面後方)
    if not SECTION: return pts, np.ones(len(pts), bool)
    d = pts[:, :2] - sm0; q = pts.copy(); q[:, 0] = d @ sd0; q[:, 1] = d @ sn0; return q, (q[:, 1] > .5) & (q[:, 1] < DEPTH) & (np.abs(q[:, 0]) < sec["s"][1])
def put(name, pts, sc, rz, coll):
    pts, k = local(np.asarray(pts, float)); rz = np.asarray(rz) - (math.atan2(sd0[1], sd0[0]) if SECTION else 0)
    if k.any(): scatter(name, pts[k], np.asarray(sc)[k], rz[k], coll)
def forest(tag, x, y, ix, H_, G_, bare, farm, city, line, extra=None):
    j, i = ix(x, y); h = H_[j, i]; p = bare[j, i] * np.clip((58 - G_[j, i]) / 16, 0, 1) * np.where(farm[j, i] > .3, .012, np.where(city[j, i] > .1, .05, .42 + .75 * clump(x, y))) * np.clip((line - h) / 5, .06, 1)
    if extra is not None: p = extra(x, y, p, j, i)
    k = rng.random(x.size) < p; x, y, h = x[k], y[k], h[k]; s_ = rng.uniform(.5, .98, x.size) * np.clip(1.15 - h / 70, .6, 1.2); con = rng.random(x.size) < np.clip((h - 9) / 12, .04, .93)
    for nm, m, c in (("TreesB", ~con, TB), ("TreesC", con, TC_)): put(nm + tag, np.stack([x[m], y[m], h[m] - .04], 1), s_[m], rng.uniform(0, 6.28, m.sum()), c)
    return x.size
def near_dam(x, y, p, j, i):
    q_ = (x - D0[0]) * fl[0] + (y - D0[1]) * fl[1]; r_ = (x - D0[0]) * sd_[0] + (y - D0[1]) * sd_[1]; p = np.where((q_ > -1.2) & (q_ < 6) & (r_ > -LB - .6) & (r_ < LA + .6), 0, p)
    return np.where(MARSH[j, i] > .4, (.10 + .9 * (clump(x * 2.2, y * 2.2) > .62)) * (H[j, i] > .32) * .8, p)                                 # 三角洲：紅樹林一叢一叢
nt_ = 0
if not SECTION: nt_ = forest("", *cand(TREE), idx, H, G, BARE, FARM, CITY, 31, near_dam)
nt_ += forest("V", *cand(TREE, VHALF, VC), vidx, VH, VG, VMASK[2], VMASK[0], VMASK[1], 26, lambda x, y, p, j, i: p * np.where(VMASK[4][j, i] > .05, .35, 1))
log("trees", nt_)

# ---------- 聚落：三角屋頂民宅、公寓、高樓、廠房 ----------
def win_mat(name, wall, sx, sz):
    m = bpy.data.materials.new(name); g = NT(m); b = g.bsdf(); t = g.add("ShaderNodeTexCoord"); se = g.add("ShaderNodeSeparateXYZ"); g.link(sock(t.outputs, "Object"), se.inputs[0])
    ge = g.add("ShaderNodeNewGeometry"); sn = g.add("ShaderNodeSeparateXYZ"); g.link(sock(ge.outputs, "Normal"), sn.inputs[0])
    fr = lambda v, s: g.math("FRACT", g.math("MULTIPLY", v, s)); box = lambda f, a, b_: g.math("MULTIPLY", g.math("GREATER_THAN", f, a), g.math("LESS_THAN", f, b_))
    w = g.math("MULTIPLY", box(fr(g.math("ADD", sock(se.outputs, "X"), sock(se.outputs, "Y")), sx), .25, .78), box(fr(sock(se.outputs, "Z"), sz), .3, .8)); w = g.math("MULTIPLY", w, g.math("LESS_THAN", sock(sn.outputs, "Z"), .5))
    oi = g.add("ShaderNodeObjectInfo"); wc = g.mix(sock(oi.outputs, "Random"), (*wall[0], 1), (*wall[1], 1)); g.link(g.mix(w, wc, (.03, .05, .07, 1)), sock(b.inputs, "Base Color")); g.link(g.mr(w, 0, 1, .85, .12), sock(b.inputs, "Roughness")); g.output(sock(b.outputs, "BSDF")); return m
def boxm(x0, x1, y0, y1, z0, z1): V = [(a, b, c) for c in (z0, z1) for a, b in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]; return V, [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (4, 5, 6, 7)]
def gable(x0, x1, y0, y1, z, t, e=.05): V = [(x0 - e, y0 - e, z - .03), (x1 + e, y0 - e, z - .03), (x1 + e, y1 + e, z - .03), (x0 - e, y1 + e, z - .03), (x0 - e, (y0 + y1) / 2, t), (x1 + e, (y0 + y1) / 2, t)]; return V, [(0, 1, 5, 4), (2, 3, 4, 5), (0, 4, 3), (1, 2, 5), (3, 2, 1, 0)]
wH = win_mat("HouseWall", ((.52, .47, .38), (.66, .63, .56)), 5, 4.2); wA = win_mat("AptWall", ((.40, .36, .31), (.62, .58, .52)), 7, 5.5); wT = win_mat("TowerWall", ((.18, .24, .28), (.42, .43, .43)), 8, 6.5)
tile = tree_mat("RoofTile", (.20, .055, .03), (.11, .075, .06)); flat = flat_mat("RoofFlat", (.25, .25, .24), .9, .2); tank = flat_mat("Tank", (.5, .52, .54), .35)
CH, CA, CT = parts_coll("Houses"), parts_coll("Apts"), parts_coll("Towers")
for k in range(4):
    q = np.random.default_rng(k + 40); a, b_, hh = .26 + .1 * q.random(), .19 + .05 * q.random(), .24 + .12 * (k % 2); ps = [(boxm(-a, a, -b_, b_, -.3, hh), 0), (gable(-a, a, -b_, b_, hh, hh + .17), 1)]
    if k > 1: ps += [(boxm(-a, -a + .22, b_, b_ + .18, -.3, hh * .8), 0), (gable(-a, -a + .22, b_, b_ + .18, hh * .8, hh * .8 + .1), 1)]
    V, F, I = join(ps); mesh_obj(f"house{k}", V, F, [wH, tile], I, CH)
    a, b_, hh = .3 + .12 * q.random(), .26 + .08 * q.random(), .65 + .5 * q.random(); ps = [(boxm(-a, a, -b_, b_, -.3, hh), 0), (boxm(-a - .02, a + .02, -b_ - .02, b_ + .02, hh, hh + .05), 1), (boxm(-.1, .08, -.1, .08, hh + .05, hh + .2), 1), (cyl(.05, .05, hh + .05, hh + .17, 8, (.17, .1)), 2)]
    V, F, I = join(ps); mesh_obj(f"apt{k}", V, F, [wA, flat, tank], I, CA)
    a, hh = .27 + .07 * q.random(), 1.5 + 1.1 * q.random(); ps = [(boxm(-a * 1.5, a * 1.5, -a * 1.4, a * 1.4, -.3, .35), 0), (boxm(-a, a, -a, a, .35, hh), 0), (boxm(-a * .7, a * .7, -a * .7, a * .7, hh, hh + .22), 0), (boxm(-a * .72, a * .72, -a * .72, a * .72, hh + .22, hh + .26), 1)]
    V, F, I = join(ps); mesh_obj(f"tower{k}", V, F, [wT, flat], I, CT)
for c in (CH, CA, CT): bpy.context.view_layer.layer_collection.children[c.name].exclude = True
B = {"h": [], "a": [], "t": []}
def town(c, ang, R, dense, ix=idx, H=H, G=G, CITY=CITY):                                  # 沿街廓排房子，街道留空；越靠市中心越高
    ca, sa = math.cos(ang), math.sin(ang); st = .82
    for a in np.arange(-R, R, st):
        for b_ in np.arange(-R, R, st):
            ia, ib = round(a / st), round(b_ / st)
            if ia % 4 == 0 or ib % 5 == 0: continue
            a2, b2 = a + rng.uniform(-.06, .06) + .8 * math.sin(b_ * .12), b_ + rng.uniform(-.06, .06); X_, Y_ = c[0] + a2 * ca - b2 * sa, c[1] + a2 * sa + b2 * ca; j, i = ix(np.array([X_]), np.array([Y_])); d = CITY[j[0], i[0]]; r = math.hypot(a, b_) / R
            if d < .1 or G[j[0], i[0]] > 14 or rng.random() > dense * (1.25 - r * .5): continue
            q = rng.random(); k = "t" if q < .55 * max(0, .42 - r) / .42 else "a" if q < .9 - r * .95 else "h"; B[k].append((X_, Y_, float(H[j[0], i[0]]), rng.uniform(.88, 1.12), ang + (math.pi / 2) * int(rng.integers(0, 2))))
P = meta["points"]; town(P["basin"], .5, 25, 1.0); town(P["port"], -.6, 21, .97)
town(VM["points"]["town"], .9, 14, .85, vidx, VH, VG, VMASK[1])
for _ in range(46):                                          # 平原上的散村與小鎮
    for _t in range(60):
        vx, vy = rng.uniform(-HALF, HALF, 2); j, i = idx(np.array([vx]), np.array([vy]))
        if FARM[j[0], i[0]] > .8: break
    else: continue
    n_ = int(rng.integers(7, 30))
    for _h in range(n_):
        X_, Y_ = vx + rng.normal() * n_ * .055, vy + rng.normal() * n_ * .055; j, i = idx(np.array([X_]), np.array([Y_]))
        if FARM[j[0], i[0]] > .4: B["h"].append((X_, Y_, float(H[j[0], i[0]]), rng.uniform(.8, 1.05), rng.choice([.3, 1.87]) + rng.normal() * .12))
for _ in range(30):
    vx, vy = VC[0] + rng.uniform(-100, 100), VC[1] + rng.uniform(-100, 100); n_ = int(rng.integers(6, 16))
    for _h in range(n_):
        X_, Y_ = vx + rng.normal() * 1.1, vy + rng.normal() * 1.1; j, i = vidx(np.array([X_]), np.array([Y_]))
        if VMASK[0][j[0], i[0]] > .4: B["h"].append((X_, Y_, float(VH[j[0], i[0]]), rng.uniform(.8, 1.05), rng.uniform(0, 3)))
for k, c in (("h", CH), ("a", CA), ("t", CT)):
    q = np.array(B[k]); put("B_" + k, q[:, :3], q[:, 3], q[:, 4], c)
log("buildings", {k: len(v) for k, v in B.items()}, round(time.time() - T0, 1))

# ---------- 光線與相機 ----------
scene.render.engine = "CYCLES"
try:
    pr = bpy.context.preferences.addons["cycles"].preferences
    for t in ("OPTIX", "CUDA"):
        try:
            pr.compute_device_type = t; pr.get_devices()
            if any(d.type == t for d in pr.devices):
                for d in pr.devices: d.use = True
                scene.cycles.device = "GPU"; log("GPU", t); break
        except Exception: pass
except Exception as e: log("gpu", e)
world = scene.world or bpy.data.worlds.new("World"); scene.world = world; world.use_nodes = True
wn = world.node_tree.nodes; wn.clear()
sky = wn.new("ShaderNodeTexSky")
types = [e.identifier for e in sky.bl_rna.properties["sky_type"].enum_items]
sky.sky_type = "MULTIPLE_SCATTERING" if "MULTIPLE_SCATTERING" in types else ("NISHITA" if "NISHITA" in types else types[0])
for k, v in (("sun_elevation", math.radians(32)), ("sun_rotation", math.radians(215)), ("altitude", 300.0)):
    try: setattr(sky, k, v)
    except Exception: pass
bg = wn.new("ShaderNodeBackground"); sock(bg.inputs, "Strength").default_value = 0.25
wo = wn.new("ShaderNodeOutputWorld"); world.node_tree.links.new(sky.outputs[0], bg.inputs[0]); world.node_tree.links.new(bg.outputs[0], sock(wo.inputs, "Surface"))
sun = bpy.data.lights.new("Sun", "SUN"); sun.energy = 2.4; sun.angle = math.radians(1.2); sun.color = (1.0, 0.95, 0.88)
so = bpy.data.objects.new("Sun", sun); scene.collection.objects.link(so); so.rotation_euler = (math.radians(58), 0, math.radians(-35))      # 和天空的太陽同方向（西南，下午）
scene.view_settings.view_transform = "AgX"
try: scene.view_settings.look = "AgX - Punchy"
except Exception: pass
scene.cycles.samples = SAMPLES; scene.cycles.use_denoising = True; scene.view_settings.exposure = -0.3
scene.render.resolution_x, scene.render.resolution_y = RES_X, RES_X * 9 // 16
cam = bpy.data.cameras.new("Cam"); cam.clip_end = 60000; co = bpy.data.objects.new("Cam", cam); scene.collection.objects.link(co); scene.camera = co
def look(p, t, lens=35):
    co.location = p; d = Vector(t) - Vector(p); co.rotation_euler = d.to_track_quat("-Z", "Y").to_euler(); cam.lens = lens
def cam_at(t, az, dist, up_, lens=35, dz=1.5):                  # az：相機在目標的哪個方位（度，0=東、90=北）
    a = math.radians(az); x, y = t[0] + math.cos(a) * dist, t[1] + math.sin(a) * dist; return ((x, y, max(up_, float(sampleH(x, y)) + 2.5)), (t[0], t[1], float(sampleH(*t)) + dz), lens)
shots = {
    "overview": ((-215, -225, 120), (-2, -4, 0), 34),
    "reservoir": cam_at(DAM["xy"], math.degrees(math.atan2(fl[1], fl[0])) + 32, 27, DAM["level"] + 7, 30, 0),
    "basin": cam_at(P["basin"], 215, 52, 27, 34),
    "delta": cam_at(P["delta"], 275, 50, 20, 30),
    "meander": cam_at(P["oxbow"], 205, 48, 20, 30),
    "gorge": cam_at(P["fan"], 190, 46, 17, 30, 6),
    "terraces": cam_at(P["terraces"], 200, 56, 20, 32),
    "east": cam_at(P["marineTerrace"], -50, 62, 17, 30, 7),
    "lagoon": cam_at(P["lagoon"], 215, 46, 18, 30),
    "waves": ((92, 66, 7), (68, 88, .5), 30), "surf": ((112, 4, 12), (82, 36, 0), 30), "mouthN": ((-6, 186, 17), (-20, 154, 0), 30), "reef": ((36, 14, 27), (76, -32, 0), 30), "mouth": cam_at(P["lagoon"], 250, 26, 9, 30),
    "strait": ((30, -215, 34), (62, -60, 0), 30), "coastN": ((-60, 215, 30), (0, 110, 0), 30), "volcE": ((VC[0] + 150, VC[1] + 70, 32), (VC[0] + 40, VC[1] + 10, 0), 30), "deltaSea": ((P["delta"][0] - 85, P["delta"][1] + 10, 17), (P["delta"][0] - 20, P["delta"][1] + 4, 0), 30),
}
VP = VM["points"]
shots.update({"overview": ((-150, -330, 165), (78, -28, 0), 33), "delta": ((P["delta"][0] - 62, P["delta"][1] - 58, 44), (P["delta"][0] - 24, P["delta"][1] + 8, 0), 31), "volcano": ((VC[0] - 78, VC[1] - 158, 62), (VC[0] + 2, VC[1] + 4, 6), 33),
    "lava": ((VP["lava"][0] + 40, VP["lava"][1] - 62, 30), (VP["cones"][1][0] - 2, VP["cones"][1][1] + 10, 9), 29), "caldera": ((VP["old"][0] - 46, VP["old"][1] + 44, 58), (VP["old"][0] + 3, VP["old"][1] - 2, 11), 31)})
if SECTION:
    shots = {"section": (tuple(c_ * VM["k"] for c_ in (6, -150, 34)), tuple(c_ * VM["k"] for c_ in (0, 12, -5)), 32)}
    for o_ in bpy.data.objects:
        if o_.name in ("Terrain", "Reservoir") or o_.name.startswith(("Rivers", "Dam", "Spill", "Pier", "Gate", "Parapet")): o_.hide_render = True
only = globals().get("ONLY") or (os.environ.get("ONLY", "").split(",") if os.environ.get("ONLY") else None)
for name, (p, t, lens) in shots.items():
    if only and name not in only: continue
    look(p, t, lens); scene.render.filepath = os.path.join(OUT, f"shot_{name}.png"); scene.render.image_settings.file_format = "PNG"
    if os.environ.get("ANIM"):                               # ANIM=秒數,每秒格數 → out/anim_名稱/0000.png…
        sec_, fps = map(float, os.environ["ANIM"].split(",")); d_ = os.path.join(OUT, "anim_" + name); os.makedirs(d_, exist_ok=True); scene.render.use_persistent_data = True
        for f_ in range(int(sec_ * fps)):
            p_ = os.path.join(d_, f"{f_:04d}.png")
            if os.path.exists(p_): continue
            for s_, r_ in TIMES: s_.default_value = 7.3 * (r_ < 2) + r_ * f_ / fps
            scene.render.filepath = p_; bpy.ops.render.render(write_still=True); log("frame", f_)
        continue
    t1 = time.time(); bpy.ops.render.render(write_still=True); log("render", name, round(time.time() - t1, 1), "s")
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "island_v2.blend"))
log("DONE", round(time.time() - T0, 1)); LOG.close()
