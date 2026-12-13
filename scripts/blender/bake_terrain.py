# 一座島・地理 —— Blender 地形烘焙腳本（Blender 5.x，Cycles）
# 用法：在 Blender 的 Python 主控台輸入
#   exec(open(r"C:\Users\User\Downloads\CLAUDE\island-blender\bake_terrain.py", encoding="utf8").read())
# 會在 out/ 產生：
#   terrain_albedo_4k.jpg / _2k.jpg  地表顏色（程式生成的草地、岩層、裂紋、沙紋）
#   terrain_ao_2k.jpg                環境光遮蔽
#   terrain_normal_4k.jpg / _2k.jpg  細部凹凸（物件空間，已轉成 three.js 的 Y 向上座標）
#   preview_*.png                    人眼高度的 Cycles 預覽圖
#   island_terrain.blend             工作檔
import bpy, os, time, math
import numpy as np

BASE = r"C:\Users\User\Downloads\CLAUDE\island-blender"
OUT = os.path.join(BASE, "out"); os.makedirs(OUT, exist_ok=True)
LOG = open(os.path.join(OUT, "log.txt"), "w", encoding="utf8")
def log(*a):
    s = " ".join(str(x) for x in a); print(s); LOG.write(s + "\n"); LOG.flush()
t0 = time.time()

N = 480; n1 = N + 1; SZ = 280.0; HALF = SZ / 2
H = np.fromfile(os.path.join(BASE, "heights-480.bin"), dtype="<i2").astype(np.float32) / 100.0
C = np.fromfile(os.path.join(BASE, "colors-480.bin"), dtype=np.uint8).reshape(-1, 3).astype(np.float32) / 255.0
assert H.size == n1 * n1 and C.shape[0] == n1 * n1
log("loaded", H.min(), H.max())

# ---------- 清空場景 ----------
scene = bpy.context.scene
for o in list(bpy.data.objects): bpy.data.objects.remove(o, do_unlink=True)
for m in list(bpy.data.meshes): bpy.data.meshes.remove(m)

# ---------- 地形網格（網頁座標 x, y=高, z  →  Blender X=x, Y=-z, Z=高） ----------
ii, jj = np.meshgrid(np.arange(n1), np.arange(n1))
xs = (-HALF + SZ * ii / N).ravel(); zs = (-HALF + SZ * jj / N).ravel()
verts = np.stack([xs, -zs, H], axis=1)
q = (jj[:-1, :-1] * n1 + ii[:-1, :-1]).ravel()
faces = np.stack([q, q + n1, q + n1 + 1, q + 1], axis=1)  # 逆時針（從上往下看），法線朝上
mesh = bpy.data.meshes.new("Terrain")
mesh.vertices.add(len(verts)); mesh.vertices.foreach_set("co", verts.astype(np.float32).ravel())
mesh.loops.add(faces.size); mesh.loops.foreach_set("vertex_index", faces.astype(np.int32).ravel())
mesh.polygons.add(len(faces)); mesh.polygons.foreach_set("loop_start", (np.arange(len(faces)) * 4).astype(np.int32))
mesh.polygons.foreach_set("loop_total", np.full(len(faces), 4, dtype=np.int32))
mesh.update(calc_edges=True); mesh.validate()
mesh.shade_smooth() if hasattr(mesh, "shade_smooth") else None
lv = np.empty(faces.size, dtype=np.int32); mesh.loops.foreach_get("vertex_index", lv)
uv = mesh.uv_layers.new(name="UVMap")
uvs = np.stack([(xs[lv] + HALF) / SZ, 1.0 - (zs[lv] + HALF) / SZ], axis=1).astype(np.float32)  # 與網頁 uv 一致（v 翻轉後對應 z）
uv.data.foreach_set("uv", uvs.ravel())
col = mesh.color_attributes.new(name="Col", type="FLOAT_COLOR", domain="POINT")
rgba = np.concatenate([C ** 2.2, np.ones((C.shape[0], 1), np.float32)], axis=1)  # 頂點色是 sRGB，轉線性
col.data.foreach_set("color", rgba.ravel())
obj = bpy.data.objects.new("Terrain", mesh); scene.collection.objects.link(obj)
bpy.context.view_layer.objects.active = obj; obj.select_set(True)
for p in mesh.polygons: p.use_smooth = True
log("mesh", len(mesh.vertices), "verts", round(time.time() - t0, 1), "s")

# ---------- 程式生成材質 ----------
mat = bpy.data.materials.new("TerrainMat"); mat.use_nodes = True
nt = mat.node_tree; nd = nt.nodes; lk = nt.links; nd.clear()
def node(t, x, y, **kw):
    n = nd.new(t); n.location = (x, y)
    for k, v in kw.items(): setattr(n, k, v)
    return n
ALIAS = {"Fac": ["Factor", "Fac"], "Factor": ["Factor", "Fac"], "Result": ["Result", "Color"], "Distance": ["Distance"]}
def _find(socks, name, typ, kind, n):
    names = ALIAS.get(name, [name])
    for nm in names:
        for s in socks:
            if (s.name == nm or s.identifier == nm) and s.enabled and (typ is None or s.type == typ): return s
    for nm in names:
        for s in socks:
            if (s.name == nm or s.identifier.split("_")[0] == nm) and (typ is None or s.type == typ): return s
    if name in ("Fac", "Factor") and kind == "out":
        for s in socks:
            if s.enabled and s.type == "VALUE": return s
    raise KeyError(f"{n.bl_idname}.{kind}:{name} have {[(s.name, s.identifier, s.type) for s in socks]}")
def inp(n, name, typ=None): return _find(n.inputs, name, typ, "in", n)
def out(n, name, typ=None): return _find(n.outputs, name, typ, "out", n)
def mix_rgb(x, y, fac, a, b, blend="MIX"):
    m = node("ShaderNodeMix", x, y); m.data_type = "RGBA"; m.blend_type = blend
    (lk.new(fac, inp(m, "Factor", "VALUE")) if not isinstance(fac, (int, float)) else setattr(inp(m, "Factor", "VALUE"), "default_value", fac))
    for s, v in ((inp(m, "A", "RGBA"), a), (inp(m, "B", "RGBA"), b)):
        lk.new(v, s) if not isinstance(v, tuple) else setattr(s, "default_value", v)
    return out(m, "Result", "RGBA")
def maprange(x, y, src, a, b):
    m = node("ShaderNodeMapRange", x, y); lk.new(src, inp(m, "Value"))
    inp(m, "From Min").default_value = a; inp(m, "From Max").default_value = b; return out(m, "Result")
def noise(x, y, vec, scale, detail=6.0, rough=0.55):
    n = node("ShaderNodeTexNoise", x, y); lk.new(vec, inp(n, "Vector"))
    inp(n, "Scale").default_value = scale; inp(n, "Detail").default_value = detail; inp(n, "Roughness").default_value = rough
    return out(n, "Fac")
def math_node(x, y, op, a, b):
    m = node("ShaderNodeMath", x, y, operation=op)
    for s, v in ((m.inputs[0], a), (m.inputs[1], b)):
        lk.new(v, s) if not isinstance(v, (int, float)) else setattr(s, "default_value", v)
    return m.outputs[0]

tc = node("ShaderNodeTexCoord", -1600, 0); pos = out(tc, "Object")
geo = node("ShaderNodeNewGeometry", -1600, -300)
sep = node("ShaderNodeSeparateXYZ", -1400, -300); lk.new(out(geo, "Normal"), sep.inputs[0])
sepP = node("ShaderNodeSeparateXYZ", -1400, 200); lk.new(pos, sepP.inputs[0])
slope = math_node(-1200, -300, "SUBTRACT", 1.0, out(sep, "Z"))
height = out(sepP, "Z")
vc = node("ShaderNodeAttribute", -1200, 400); vc.attribute_name = "Col"

# 草地與平原：多層雜訊造成濃淡斑塊
n_big = noise(-1000, 300, pos, 0.18, 4); n_mid = noise(-1000, 150, pos, 1.1, 8); n_fine = noise(-1000, 0, pos, 7.0, 4)
var = math_node(-800, 200, "ADD", math_node(-900, 250, "MULTIPLY", n_big, 0.5), math_node(-900, 120, "MULTIPLY", n_mid, 0.35))
var = math_node(-700, 150, "ADD", var, math_node(-800, 60, "MULTIPLY", n_fine, 0.15))
shade = maprange(-600, 150, var, 0.2, 0.8)
dark = mix_rgb(-500, 350, 0.38, out(vc, "Color"), (0.0, 0.0, 0.0, 1.0), "MULTIPLY")
base = mix_rgb(-350, 300, shade, dark, out(vc, "Color"))

# 岩層：沿高度的層理＋裂紋（Voronoi），只出現在陡坡
wave = node("ShaderNodeTexWave", -1000, -500); wave.wave_type = "BANDS"; wave.bands_direction = "Z"
lk.new(pos, inp(wave, "Vector")); inp(wave, "Scale").default_value = 0.55; inp(wave, "Distortion").default_value = 2.5; inp(wave, "Detail").default_value = 4.0
vor = node("ShaderNodeTexVoronoi", -1000, -750); vor.feature = "DISTANCE_TO_EDGE" if hasattr(vor, "feature") else None
lk.new(pos, inp(vor, "Vector")); inp(vor, "Scale").default_value = 2.2
cracks = maprange(-800, -750, out(vor, "Distance"), 0.0, 0.08)
rockA = (0.32, 0.29, 0.25, 1.0); rockB = (0.55, 0.52, 0.47, 1.0)
rock = mix_rgb(-600, -500, out(wave, "Fac"), rockA, rockB)
rock = mix_rgb(-450, -600, cracks, (0.14, 0.12, 0.10, 1.0), rock)
rockMask = maprange(-800, -300, slope, 0.52, 0.80)
rockMask = math_node(-650, -300, "MULTIPLY", rockMask, maprange(-750, -420, height, 2.0, 5.0))
rock = mix_rgb(-300, -550, 0.35, rock, out(vc, "Color"))
# 樹冠：綠地且有高度、坡度不太陡的地方，加上一顆顆深色樹冠
vor2 = node("ShaderNodeTexVoronoi", -1000, 700); lk.new(pos, inp(vor2, "Vector")); inp(vor2, "Scale").default_value = 3.2
crown = maprange(-800, 700, out(vor2, "Distance"), 0.05, 0.42)
sepC = node("ShaderNodeSeparateColor", -1000, 900); lk.new(out(vc, "Color"), sepC.inputs[0])
green = maprange(-800, 900, math_node(-900, 900, "SUBTRACT", sepC.outputs[1], math_node(-950, 950, "MAXIMUM", sepC.outputs[0], sepC.outputs[2])), 0.02, 0.07)
forest = math_node(-650, 850, "MULTIPLY", green, maprange(-750, 800, height, 4.5, 8.0))
forest = math_node(-550, 800, "MULTIPLY", forest, maprange(-650, 760, slope, 0.62, 0.45))
crownCol = mix_rgb(-450, 700, crown, (0.0, 0.0, 0.0, 1.0), (1.0, 1.0, 1.0, 1.0))
treeTint = mix_rgb(-350, 650, 0.55, base, crownCol, "MULTIPLY")
base = mix_rgb(-300, 550, forest, base, treeTint)
col1 = mix_rgb(-200, 100, rockMask, base, rock)

# 沙灘：海拔 0～1 之間的波紋
ripple = node("ShaderNodeTexWave", -1000, -1000); ripple.wave_type = "BANDS"; ripple.bands_direction = "X"
lk.new(pos, inp(ripple, "Vector")); inp(ripple, "Scale").default_value = 3.0; inp(ripple, "Distortion").default_value = 3.0
beach = math_node(-600, -900, "MULTIPLY", maprange(-800, -900, height, 1.0, 0.25), maprange(-800, -1050, height, -0.6, 0.1))
sandCol = mix_rgb(-450, -1000, out(ripple, "Fac"), (0.62, 0.55, 0.40, 1.0), (0.78, 0.71, 0.54, 1.0))
col2 = mix_rgb(-50, -100, math_node(-300, -900, "MULTIPLY", beach, 0.55), col1, sandCol)

# 凹凸：岩石裂紋與層理、草地微起伏
bumpH = math_node(-400, -1300, "ADD", math_node(-550, -1250, "ADD", math_node(-600, -1200, "MULTIPLY", n_fine, 0.25), math_node(-600, -1150, "MULTIPLY", forest, math_node(-700, -1150, "SUBTRACT", 1.0, crown))), math_node(-550, -1400, "MULTIPLY", rockMask, math_node(-700, -1400, "ADD", cracks, out(wave, "Fac"))))
bump = node("ShaderNodeBump", -150, -1200); inp(bump, "Strength").default_value = 0.55; inp(bump, "Distance").default_value = 0.06
lk.new(bumpH, inp(bump, "Height"))
bsdf = node("ShaderNodeBsdfPrincipled", 200, 0)
lk.new(col2, inp(bsdf, "Base Color")); lk.new(out(bump, "Normal"), inp(bsdf, "Normal")); inp(bsdf, "Roughness").default_value = 0.92
mo = node("ShaderNodeOutputMaterial", 500, 0); lk.new(bsdf.outputs[0], inp(mo, "Surface"))
mesh.materials.append(mat)
log("material ok")

# ---------- Cycles 設定（有顯示卡就用顯示卡） ----------
scene.render.engine = "CYCLES"
try:
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for t in ("OPTIX", "CUDA", "HIP", "ONEAPI", "METAL"):
        try:
            prefs.compute_device_type = t; prefs.get_devices()
            if any(d.type == t for d in prefs.devices):
                for d in prefs.devices: d.use = True
                scene.cycles.device = "GPU"; log("GPU", t); break
        except Exception: pass
except Exception as e: log("gpu setup skipped", e)
scene.cycles.use_denoising = False

def bake(name, size, btype, samples, data=False, **kw):
    img = bpy.data.images.new(name, size, size, float_buffer=False, is_data=data)
    tn = nd.new("ShaderNodeTexImage"); tn.image = img; tn.location = (500, -400)
    nd.active = tn; tn.select = True
    scene.cycles.samples = samples
    t = time.time(); bpy.ops.object.bake(type=btype, margin=8, use_clear=True, **kw)
    log("baked", name, btype, size, round(time.time() - t, 1), "s")
    nd.remove(tn); return img
def save(img, path):
    img.filepath_raw = path; img.file_format = "PNG"; img.save(); log("saved", os.path.basename(path))

# 地表顏色（只取材質顏色，不含光影，讓網頁的日夜光線照在上面）
save(bake("albedo", 4096, "DIFFUSE", 1, pass_filter={"COLOR"}), os.path.join(OUT, "terrain_albedo.png"))
# 細部凹凸：物件空間法線，軸向轉成 three.js（X, Y=上, Z=-Blender Y）
save(bake("normal", 4096, "NORMAL", 1, data=True, normal_space="OBJECT", normal_r="POS_X", normal_g="POS_Z", normal_b="NEG_Y"), os.path.join(OUT, "terrain_normal.png"))
# 環境光遮蔽：山谷、溝谷、坡腳變暗
scene.world = bpy.data.worlds.new("W") if scene.world is None else scene.world
scene.world.light_settings.distance = 6.0
save(bake("ao", 2048, "AO", 128, data=True), os.path.join(OUT, "terrain_ao.png"))

# ---------- 預覽：人眼高度的 Cycles 算圖 ----------
scene.world.use_nodes = True
wn = scene.world.node_tree.nodes; wn.clear()
sky = wn.new("ShaderNodeTexSky")
try: sky.sky_type = "MULTIPLE_SCATTERING" if "MULTIPLE_SCATTERING" in [e.identifier for e in sky.bl_rna.properties["sky_type"].enum_items] else "NISHITA"; sky.sun_elevation = math.radians(28); sky.sun_rotation = math.radians(210)
except Exception as e: log("sky", e)
bg = wn.new("ShaderNodeBackground"); bg.inputs["Strength"].default_value = 0.2
wo = wn.new("ShaderNodeOutputWorld")
scene.world.node_tree.links.new(sky.outputs[0], bg.inputs[0]); scene.world.node_tree.links.new(bg.outputs[0], wo.inputs[0])
sun = bpy.data.lights.new("Sun", "SUN"); sun.energy = 2.2; sun.angle = math.radians(1.5)
so = bpy.data.objects.new("Sun", sun); scene.collection.objects.link(so); so.rotation_euler = (math.radians(62), 0, math.radians(210))
# 海面
bpy.ops.mesh.primitive_plane_add(size=2000, location=(0, 0, 0)); sea = bpy.context.active_object
sm = bpy.data.materials.new("Sea"); sm.use_nodes = True; sp = next(n for n in sm.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
sp.inputs["Base Color"].default_value = (0.02, 0.12, 0.2, 1); sp.inputs["Roughness"].default_value = 0.08
try: sp.inputs["Transmission Weight"].default_value = 0.6
except Exception: pass
sea.data.materials.append(sm)
cam = bpy.data.cameras.new("Cam"); cam.lens = 28; co = bpy.data.objects.new("Cam", cam); scene.collection.objects.link(co); scene.camera = co
scene.render.resolution_x, scene.render.resolution_y = 1600, 900
scene.cycles.samples = 64; scene.cycles.use_denoising = True; scene.view_settings.exposure = -0.4
scene.view_settings.view_transform = "AgX" if "AgX" in [v.identifier for v in bpy.types.ColorManagedViewSettings.bl_rna.properties["view_transform"].enum_items] else "Filmic"
shots = {  # 名稱：(相機位置, 看向) —— 網頁座標 (x, 高, z)
    "valley": ((-14, 14, 14), (10, 10, -12)),
    "fan": ((-40, 9, 22), (0, 4, 0)),
    "coast_east": ((70, 12, 30), (40, 14, 0)),
}
def to_b(p): return (p[0], -p[2], p[1])
for name, (p, tgt) in shots.items():
    co.location = to_b(p); d = np.array(to_b(tgt)) - np.array(to_b(p))
    co.rotation_euler = (math.atan2(math.hypot(d[0], d[1]), -d[2]), 0, math.atan2(d[1], d[0]) - math.pi / 2)
    scene.render.filepath = os.path.join(OUT, f"preview_{name}.png"); scene.render.image_settings.file_format = "PNG"
    t = time.time(); bpy.ops.render.render(write_still=True); log("render", name, round(time.time() - t, 1), "s")

bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "island_terrain.blend"))
log("DONE", round(time.time() - t0, 1), "s")
LOG.close()
