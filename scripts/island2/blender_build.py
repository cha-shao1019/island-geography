# 家鄉島第二版：在 Blender 建出地形、海、河流、水庫、水壩，並從斜角算預覽圖。
# 在 Blender 的 Python 主控台：
#   exec(open(r"C:/Users/User/Downloads/CLAUDE/island-blender/v2/blender_build.py", encoding="utf8").read())
import bpy, bmesh, os, json, math, time
import numpy as np
from mathutils import Vector

BASE = r"C:\Users\User\Downloads\CLAUDE\island-blender\v2"
OUT = os.path.join(BASE, "out"); os.makedirs(OUT, exist_ok=True)
LOG = open(os.path.join(OUT, "log.txt"), "w", encoding="utf8")
def log(*a):
    s = " ".join(str(x) for x in a); print(s); LOG.write(s + "\n"); LOG.flush()
T0 = time.time()
meta = json.load(open(os.path.join(BASE, "water.json"), encoding="utf8"))
N = meta["n"]; HALF = meta["half"]; CELL = 2 * HALF / (N - 1)
H = np.fromfile(os.path.join(BASE, "height.f32"), dtype="<f4").reshape(N, N)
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
terrain, tv = grid_mesh("Terrain", H)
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
fz = g.mr(g.math("ADD", z, g.math("MULTIPLY", nmid, 6.0)), 4.0, 9.0)
az = g.mr(g.math("ADD", z, g.math("MULTIPLY", nmid, 5.0)), 26.0, 32.0)
col = g.mix(fz, lowland, forest); col = g.mix(az, col, alpine)
# 岩石：陡坡（層理＋裂隙）
wave = g.add("ShaderNodeTexWave", wave_type="BANDS", bands_direction="Z"); g.set(sock(wave.inputs, "Vector"), pos)
sock(wave.inputs, "Scale").default_value = 0.9; sock(wave.inputs, "Distortion").default_value = 3.0; sock(wave.inputs, "Detail").default_value = 3.0
cr = g.mr(g.noise(pos, 1.4, 8, 0.7), 0.35, 0.65)
rock = g.mix(sock(wave.outputs, "Fac"), C(0.10, 0.09, 0.075), C(0.20, 0.18, 0.15)); rock = g.mix(cr, C(0.06, 0.055, 0.05), rock)
rmask = g.mr(g.math("ADD", slope, g.math("MULTIPLY", nmid, 0.12)), 0.45, 0.65)
col = g.mix(rmask, col, rock)
# 沙灘與河岸濕沙、海底
sand = g.mix(nfine, C(0.40, 0.34, 0.22), C(0.50, 0.44, 0.30))
beach = g.math("MULTIPLY", g.mr(z, 1.3, 0.5), g.mr(slope, 0.25, 0.1))
col = g.mix(beach, col, sand)
seabed = g.mix(g.mr(z, -0.3, -6.0), C(0.16, 0.15, 0.09), C(0.015, 0.04, 0.05))
col = g.mix(g.mr(z, 0.05, -0.3), col, seabed)
bump = g.add("ShaderNodeBump"); sock(bump.inputs, "Strength").default_value = 0.6; sock(bump.inputs, "Distance").default_value = 0.08
g.set(sock(bump.inputs, "Height"), g.math("ADD", g.math("MULTIPLY", nfine, 0.4), g.math("MULTIPLY", rmask, cr)))
b = g.bsdf(); g.link(col, sock(b.inputs, "Base Color")); g.link(sock(bump.outputs, "Normal"), sock(b.inputs, "Normal"))
sock(b.inputs, "Roughness").default_value = 0.9
g.output(sock(b.outputs, "BSDF"))
terrain.data.materials.append(mat)

# ---------- 水的材質：淺處透明、深處藍綠（體積吸收） ----------
def water_mat(name, tint=(0.08, 0.32, 0.42), dens=0.18, rough=0.03, foam=False):
    m = bpy.data.materials.new(name); w = NT(m)
    bb = w.bsdf()
    sock(bb.inputs, "Base Color").default_value = (0.9, 0.97, 1.0, 1)
    sock(bb.inputs, "Roughness").default_value = rough; sock(bb.inputs, "IOR").default_value = 1.333
    sock(bb.inputs, "Transmission Weight").default_value = 1.0
    tc2 = w.add("ShaderNodeTexCoord")
    wv = w.noise(sock(tc2.outputs, "Object"), 1.2, 4, 0.5)
    bmp = w.add("ShaderNodeBump"); sock(bmp.inputs, "Strength").default_value = 0.08; w.set(sock(bmp.inputs, "Height"), wv)
    w.link(sock(bmp.outputs, "Normal"), sock(bb.inputs, "Normal"))
    vol = w.add("ShaderNodeVolumeAbsorption"); sock(vol.inputs, "Color").default_value = (*tint, 1); sock(vol.inputs, "Density").default_value = dens
    w.output(sock(bb.outputs, "BSDF"), sock(vol.outputs, "Volume"))
    return m
SEA = water_mat("Sea", (0.02, 0.30, 0.42), 0.55)
FRESH = water_mat("Fresh", (0.25, 0.42, 0.30), 0.35, 0.02)
RES_M = water_mat("Reservoir", (0.10, 0.36, 0.40), 0.30, 0.015)

# 海：一塊有厚度的海水（體積吸收需要封閉體）
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, -11))
sea = bpy.context.active_object; sea.name = "Sea"; sea.scale = (6000, 6000, 22)
sea.data.materials.append(SEA)

# ---------- 河流：沿中心線做帶狀網格（UV 順著水流，之後網頁可以讓水面流動） ----------
def ribbon(name, xy, w0, w1, zfun, mat):
    xy = np.asarray(xy, float); n = len(xy)
    bm = bmesh.new(); uv_l = bm.loops.layers.uv.new("UVMap"); prev = None; vs = []
    seg = np.r_[0, np.cumsum(np.hypot(*np.diff(xy, axis=0).T))]
    for i in range(n):
        t = i / (n - 1); d = xy[min(i + 1, n - 1)] - xy[max(i - 1, 0)]; d = d / (np.linalg.norm(d) + 1e-9)
        nx, ny = -d[1], d[0]; w = (w0 + (w1 - w0) * t) * 1.15
        z = zfun(t, xy[i])
        vs.append((bm.verts.new((xy[i][0] + nx * w, xy[i][1] + ny * w, z)), bm.verts.new((xy[i][0] - nx * w, xy[i][1] - ny * w, z)), seg[i]))
    for i in range(n - 1):
        a, b_, s0 = vs[i]; c, d_, s1 = vs[i + 1]
        f = bm.faces.new((a, b_, d_, c))
        for lp, uv in zip(f.loops, ((0, s0), (1, s0), (1, s1), (0, s1))): lp[uv_l].uv = (uv[0], uv[1] / 10)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); scene.collection.objects.link(ob); me.materials.append(mat)
    sol = ob.modifiers.new("thick", "SOLIDIFY"); sol.thickness = 1.2; sol.offset = -1
    return ob
def sampleH(x, y):
    fx = (x + HALF) / CELL; fy = (HALF - y) / CELL
    i, j = int(np.clip(fx, 0, N - 2)), int(np.clip(fy, 0, N - 2)); u, v = fx - i, fy - j
    return float(H[j, i] * (1 - u) * (1 - v) + H[j, i + 1] * u * (1 - v) + H[j + 1, i] * (1 - u) * v + H[j + 1, i + 1] * u * v)
DAM = meta["dam"]
for name, r in meta["rivers"].items():
    xy = np.array(r["xy"]); bed = np.array(r["bed"])
    def zf(t, p, bed=bed): return max(float(np.interp(t, np.linspace(0, 1, len(bed)), bed)) + 0.42, 0.02)
    if name == "basin":   # 水壩上游換成水庫，河流從壩下開始
        k = int(np.argmin(np.hypot(xy[:, 0] - DAM["xy"][0], xy[:, 1] - DAM["xy"][1])))
        sub = xy[k + 1:]; subb = bed[k + 1:]
        ribbon("River_basin", sub, r["w"][0] + 0.3, r["w"][1], lambda t, p, b=subb: max(float(np.interp(t, np.linspace(0, 1, len(b)), b)) + 0.42, 0.02), FRESH)
        ribbon("River_basin_up", xy[:k - 2], r["w"][0], r["w"][0] + 0.3, lambda t, p, b=bed[:k - 2]: float(np.interp(t, np.linspace(0, 1, len(b)), b)) + 0.42, FRESH)
    else:
        ribbon("River_" + name, xy, r["w"][0], r["w"][1], zf, FRESH)
for i, p in enumerate(meta["distributaries"]):
    ribbon(f"Distrib_{i}", p, 0.7, 1.2, lambda t, q: 0.03, FRESH)
log("rivers ok")

# ---------- 水庫：水位面＋壩體 ----------
try:
    img = bpy.data.images.load(os.path.join(BASE, "reservoir.png")); arr = np.empty(img.size[0] * img.size[1] * img.channels, np.float32); img.pixels.foreach_get(arr); px = arr.reshape(N, N, img.channels)[::-1, :, 0] > 0.5
    bpy.data.images.remove(img)
except Exception as e:
    log("reservoir mask", e); px = np.zeros((N, N), bool)
grow = px.copy()
for _ in range(2): grow = grow | np.roll(grow, 1, 0) | np.roll(grow, -1, 0) | np.roll(grow, 1, 1) | np.roll(grow, -1, 1)
resv, _ = grid_mesh("Reservoir", np.full((N, N), DAM["level"], np.float32), keep=grow)
resv.data.materials.append(RES_M)
sol = resv.modifiers.new("thick", "SOLIDIFY"); sol.thickness = 8; sol.offset = -1

# 壩：混凝土拱壩，壩頂比水位高 1.6，底部嵌進河谷
rb = np.array(meta["rivers"]["basin"]["xy"]); k = int(np.argmin(np.hypot(rb[:, 0] - DAM["xy"][0], rb[:, 1] - DAM["xy"][1])))
fl = rb[min(k + 1, len(rb) - 1)] - rb[max(k - 1, 0)]; fl /= np.linalg.norm(fl); side = np.array([-fl[1], fl[0]])
crest = DAM["level"] + 1.6
# 找出兩岸山壁比壩頂高的位置 → 壩長
def span(sgn):
    for t in np.arange(0.5, 40, 0.25):
        p = np.array(DAM["xy"]) + side * t * sgn
        if sampleH(*p) > crest + 0.6: return t + 1.0
    return 20
L1, L2 = span(1), span(-1)
bm = bmesh.new()
segs = 28; prof = [(-1.6, 0), (-0.6, 0), (-0.45, 1), (0.45, 1), (2.8, 0)]   # 斷面（上游 -，下游 +），y 為高度比例
rows = []
for i in range(segs + 1):
    t = -L2 + (L1 + L2) * i / segs
    arch = 1.4 * (1 - (2 * (t + L2) / (L1 + L2) - 1) ** 2)                 # 往上游拱
    c = np.array(DAM["xy"]) + side * t - fl * arch
    base = min(sampleH(*c), DAM["bed"]) - 2.0
    row = []
    for (o, hf) in prof:
        p = c + fl * o * (1 + (1 - hf) * 2.2)
        row.append(bm.verts.new((p[0], p[1], base + (crest - base) * hf if hf > 0 else base)))
    rows.append(row)
for i in range(segs):
    for j in range(len(prof) - 1):
        bm.faces.new((rows[i][j], rows[i + 1][j], rows[i + 1][j + 1], rows[i][j + 1]))
me = bpy.data.meshes.new("Dam"); bm.to_mesh(me); bm.free()
dam = bpy.data.objects.new("Dam", me); scene.collection.objects.link(dam)
cm = bpy.data.materials.new("Concrete"); cg = NT(cm); cb = cg.bsdf()
ctc = cg.add("ShaderNodeTexCoord"); cn = cg.noise(sock(ctc.outputs, "Object"), 4.0, 6)
cg.link(cg.mix(cn, (0.52, 0.51, 0.48, 1), (0.66, 0.65, 0.61, 1)), sock(cb.inputs, "Base Color")); sock(cb.inputs, "Roughness").default_value = 0.85
cg.output(sock(cb.outputs, "BSDF")); me.materials.append(cm)
sol = dam.modifiers.new("thick", "SOLIDIFY"); sol.thickness = 0.4
log("dam span", round(L1 + L2, 1), "crest", round(crest, 1))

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
so = bpy.data.objects.new("Sun", sun); scene.collection.objects.link(so); so.rotation_euler = (math.radians(58), 0, math.radians(215))
scene.view_settings.view_transform = "AgX"
try: scene.view_settings.look = "AgX - Punchy"
except Exception: pass
scene.cycles.samples = 96; scene.cycles.use_denoising = True; scene.view_settings.exposure = -0.3
scene.render.resolution_x, scene.render.resolution_y = 1600, 900
cam = bpy.data.cameras.new("Cam"); co = bpy.data.objects.new("Cam", cam); scene.collection.objects.link(co); scene.camera = co
def look(p, t, lens=35):
    co.location = p; d = Vector(t) - Vector(p); co.rotation_euler = d.to_track_quat("-Z", "Y").to_euler(); cam.lens = lens
P = meta["points"]
shots = {
    "overview": ((-120, -250, 150), (10, 10, 0), 30),
    "reservoir": ((DAM["xy"][0] + 30, DAM["xy"][1] - 45, DAM["level"] + 22), (DAM["xy"][0] - 6, DAM["xy"][1] + 8, DAM["level"]), 32),
    "dam_down": ((DAM["xy"][0] + fl[0] * 34 + side[0] * 12, DAM["xy"][1] + fl[1] * 34 + side[1] * 12, DAM["level"] + 10), (DAM["xy"][0], DAM["xy"][1], DAM["level"] - 2), 35),
    "delta": ((P["delta"][0] + 55, P["delta"][1] - 55, 34), (P["delta"][0] - 5, P["delta"][1] + 5, 0), 30),
    "meander": ((P["oxbow"][0] + 40, P["oxbow"][1] - 50, 30), (P["oxbow"][0], P["oxbow"][1], 2), 30),
    "east": ((P["marineTerrace"][0] + 70, P["marineTerrace"][1] - 40, 30), (P["marineTerrace"][0], P["marineTerrace"][1] + 10, 10), 30),
}
only = globals().get("ONLY")
for name, (p, t, lens) in shots.items():
    if only and name not in only: continue
    look(p, t, lens); scene.render.filepath = os.path.join(OUT, f"shot_{name}.png"); scene.render.image_settings.file_format = "PNG"
    t1 = time.time(); bpy.ops.render.render(write_still=True); log("render", name, round(time.time() - t1, 1), "s")
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "island_v2.blend"))
log("DONE", round(time.time() - T0, 1)); LOG.close()
