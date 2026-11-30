# Renders the front of a beige 90s CRT TV for the Movie Night phone view.
# Run: blender --background --factory-startup --python bezel.py -- <out_dir> [samples]
# Output: crt-bezel.png (frame with a transparent screen hole) and crt-glass.png (reflections only).
import bpy, bmesh, math, sys, os
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = argv[0] if argv else "/tmp"
SAMPLES = int(argv[1]) if len(argv) > 1 else 96

# ---- layout in image pixels (iPhone 3x: 390 x 844 CSS px) ----
W, H = 1170, 2532
SIDE, TOP, BOTTOM = 54, 66, 240          # visible plastic around the glass
HOLE_R = 60                               # corner radius of the glass opening
S = 0.01                                  # 1 px = 0.01 Blender units

def px(x, y):  # image px (origin top-left) -> world (origin centre, y up)
    return ((x - W / 2) * S, (H / 2 - y) * S)

# opening (innermost visible edge, i.e. the glass) in image px
HX0, HY0, HX1, HY1 = SIDE, TOP, W - SIDE, H - BOTTOM

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# ---------- helpers ----------
def rrect(x0, y0, x1, y1, r, z, n=14):
    """Rounded rect loop (image px), counter-clockwise from the top-right corner, as world points."""
    r = max(0.5, min(r, (x1 - x0) / 2 - 1, (y1 - y0) / 2 - 1))
    cs = [(x1 - r, y0 + r, -90), (x0 + r, y0 + r, -180), (x0 + r, y1 - r, -270), (x1 - r, y1 - r, -360)]
    pts = []
    for cx, cy, a0 in cs:
        for i in range(n + 1):
            a = math.radians(a0 + 90 - 90 * i / n)
            x, y = cx + r * math.cos(a), cy + r * math.sin(a)
            wx, wy = px(x, y)
            pts.append(Vector((wx, wy, z)))
    return pts

def loop_from_hole(expand, z, extra_r=0):
    return rrect(HX0 - expand, HY0 - expand, HX1 + expand, HY1 + expand, HOLE_R + expand + extra_r, z)

def make_mat(name, color, rough=0.5, metal=0.0, spec=0.5, bump=0.0, bump_scale=60.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if "Specular IOR Level" in b.inputs:
        b.inputs["Specular IOR Level"].default_value = spec
    if bump:
        tex = nt.nodes.new("ShaderNodeTexNoise"); tex.inputs["Scale"].default_value = bump_scale
        tex.inputs["Detail"].default_value = 8
        bn = nt.nodes.new("ShaderNodeBump"); bn.inputs["Strength"].default_value = bump
        bn.inputs["Distance"].default_value = 0.002
        nt.links.new(tex.outputs["Fac"], bn.inputs["Height"])
        nt.links.new(bn.outputs["Normal"], b.inputs["Normal"])
    return m

# beige plastic, a touch of fine texture (sRGB ~ #d6cec0)
plastic = make_mat("plastic", (0.80, 0.74, 0.63), rough=0.46, spec=0.45, bump=0.05, bump_scale=900)

# ---------- the frame: outer edge -> flat front -> soft rounded edge -> chamfer -> small lip ----------
loops = [
    (rrect(-60, -60, W + 60, H + 60, 1, 0.0), "front"),
    (loop_from_hole(44, 0.0, 8), "front"),        # where the chamfer begins
    (loop_from_hole(37, -0.03, 6), "edge"),       # rounded edge
    (loop_from_hole(31, -0.10, 3), "edge"),
    (loop_from_hole(6, -0.42), "chamfer"),        # down the chamfer to the glass
    (loop_from_hole(0, -0.50), "lip"),            # a little inner lip that meets the glass
]
bm = bmesh.new()
vloops = [[bm.verts.new(p) for p in L] for L, _ in loops]
n = len(vloops[0])
for a, b in zip(vloops, vloops[1:]):
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((a[i], a[j], b[j], b[i]))
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
# make sure the front faces the camera (+z)
if sum(f.normal.z for f in bm.faces) < 0:
    bmesh.ops.reverse_faces(bm, faces=bm.faces)
for f in bm.faces:
    f.smooth = True
me = bpy.data.meshes.new("frame"); bm.to_mesh(me); bm.free()
frame = bpy.data.objects.new("frame", me); scene.collection.objects.link(frame)
frame.data.materials.append(plastic)

# ---------- chin details ----------
chin_cy = H - BOTTOM / 2 - 18          # vertical centre of the chin (image px)
def box(name, cx, cy, w, h, depth, mat, bevel=4):
    bpy.ops.mesh.primitive_cube_add(size=1)
    o = bpy.context.active_object; o.name = name
    wx, wy = px(cx, cy)
    o.location = (wx, wy, depth / 2)
    o.scale = (w * S, h * S, depth)
    bpy.ops.object.transform_apply(scale=True)
    md = o.modifiers.new("bev", "BEVEL"); md.width = bevel * S; md.segments = 5
    o.data.materials.append(mat)
    for p in o.data.polygons: p.use_smooth = True
    return o

# small badge, brushed silver, centred above the grille
badge_mat = make_mat("badge", (0.72, 0.71, 0.70), rough=0.28, metal=0.85)
box("badge", W / 2, chin_cy - 34, 150, 30, 0.035, badge_mat, bevel=5)

# speaker grille: a recessed dark strip with rows of slots (brick texture mask)
grille = bpy.data.materials.new("grille"); grille.use_nodes = True
nt = grille.node_tree; bsdf = nt.nodes["Principled BSDF"]
coord = nt.nodes.new("ShaderNodeTexCoord")
brick = nt.nodes.new("ShaderNodeTexBrick")
brick.inputs["Scale"].default_value = 1.0
brick.inputs["Mortar Size"].default_value = 0.04
brick.inputs["Brick Width"].default_value = 0.2
brick.inputs["Row Height"].default_value = 0.11
brick.offset = 0.5
brick.inputs["Color1"].default_value = (0.012, 0.011, 0.010, 1)   # holes
brick.inputs["Color2"].default_value = (0.012, 0.011, 0.010, 1)
brick.inputs["Mortar"].default_value = (0.74, 0.68, 0.58, 1)      # plastic between the slots
nt.links.new(coord.outputs["Object"], brick.inputs["Vector"])
nt.links.new(brick.outputs["Color"], bsdf.inputs["Base Color"])
bn = nt.nodes.new("ShaderNodeBump"); bn.inputs["Strength"].default_value = 0.6; bn.inputs["Distance"].default_value = 0.004
nt.links.new(brick.outputs["Fac"], bn.inputs["Height"]); nt.links.new(bn.outputs["Normal"], bsdf.inputs["Normal"])
bsdf.inputs["Roughness"].default_value = 0.6
bpy.ops.mesh.primitive_plane_add(size=1)
g = bpy.context.active_object; g.name = "grille"
gw, gh = W - 2 * 150, 40
wx, wy = px(W / 2, chin_cy + 38)
g.location = (wx, wy, 0.0015); g.scale = (gw * S, gh * S, 1)
bpy.ops.object.transform_apply(scale=True)
g.data.materials.append(grille)

# a small round power button, bottom right of the chin
bpy.ops.mesh.primitive_cylinder_add(radius=17 * S, depth=0.03, vertices=48)
btn = bpy.context.active_object
btn.location = (*px(W - 120, chin_cy - 34), 0.015)
md = btn.modifiers.new("bev", "BEVEL"); md.width = 4 * S; md.segments = 4
btn.data.materials.append(make_mat("button", (0.58, 0.53, 0.45), rough=0.5))
for p in btn.data.polygons: p.use_smooth = True

# ---------- camera: orthographic, straight on ----------
cam_data = bpy.data.cameras.new("cam"); cam_data.type = "ORTHO"; cam_data.ortho_scale = H * S
cam = bpy.data.objects.new("cam", cam_data); cam.location = (0, 0, 10); scene.collection.objects.link(cam)
scene.camera = cam

# ---------- lighting: the warm table lamp up and to the right, soft fill from the room ----------
def area(name, loc, rot, size, energy, color):
    d = bpy.data.lights.new(name, "AREA"); d.size = size; d.energy = energy; d.color = color
    o = bpy.data.objects.new(name, d); o.location = loc; o.rotation_euler = rot
    scene.collection.objects.link(o); return o
area("lamp", (9, 13, 7), (math.radians(-52), math.radians(40), 0), 6, 3600, (1.0, 0.80, 0.58))
area("fill", (-10, -2, 12), (math.radians(8), math.radians(-38), 0), 14, 900, (0.95, 0.9, 0.85))
area("rim", (0, -16, 5), (math.radians(70), 0, 0), 10, 400, (1.0, 0.85, 0.7))

world = bpy.data.worlds.new("world"); scene.world = world; world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.20, 0.16, 0.12, 1)
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 1.0

# ---------- render settings ----------
scene.render.engine = "CYCLES"
try:
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "METAL"; prefs.get_devices()
    for d in prefs.devices: d.use = True
    scene.cycles.device = "GPU"
except Exception as e:
    print("GPU unavailable, using CPU:", e)
scene.cycles.samples = SAMPLES
scene.cycles.use_denoising = True
scene.render.resolution_x, scene.render.resolution_y = W, H
scene.render.resolution_percentage = 100
scene.render.film_transparent = True
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGBA"
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Base Contrast" if "AgX - Base Contrast" in [l.identifier for l in bpy.types.ColorManagedViewSettings.bl_rna.properties["look"].enum_items_static] else "None"

scene.render.filepath = os.path.join(OUT, "crt-bezel.png")
bpy.ops.render.render(write_still=True)
print("WROTE", scene.render.filepath)

# =====================================================================
# Second render: the curved glass on its own, reflecting the lamp and a window.
# Rendered black with reflections, then turned into white-with-alpha so the page shows through.
# =====================================================================
for o in list(scene.objects):
    if o.type in ("MESH",): bpy.data.objects.remove(o, do_unlink=True)

GW, GH = HX1 - HX0, HY1 - HY0
bpy.ops.mesh.primitive_grid_add(x_subdivisions=60, y_subdivisions=120, size=1)
glass = bpy.context.active_object
glass.scale = (GW * S, GH * S, 1); bpy.ops.object.transform_apply(scale=True)
# bulge it like a CRT face: a shallow cap
R = 40.0
for v in glass.data.vertices:
    d2 = v.co.x ** 2 + v.co.y ** 2
    v.co.z = math.sqrt(max(R * R - d2, 0)) - R
for p in glass.data.polygons: p.use_smooth = True
gm = bpy.data.materials.new("glass"); gm.use_nodes = True
gb = gm.node_tree.nodes["Principled BSDF"]
gb.inputs["Base Color"].default_value = (0, 0, 0, 1)
gb.inputs["Roughness"].default_value = 0.12
if "Specular IOR Level" in gb.inputs: gb.inputs["Specular IOR Level"].default_value = 0.5
glass.data.materials.append(gm)

def emitter(name, loc, rot, w, h, strength, color):
    bpy.ops.mesh.primitive_plane_add(size=1)
    o = bpy.context.active_object; o.name = name
    o.location = loc; o.rotation_euler = rot; o.scale = (w, h, 1)
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; nt.nodes.remove(nt.nodes["Principled BSDF"])
    em = nt.nodes.new("ShaderNodeEmission"); em.inputs["Strength"].default_value = strength
    em.inputs["Color"].default_value = (*color, 1)
    nt.links.new(em.outputs["Emission"], nt.nodes["Material Output"].inputs["Surface"])
    o.data.materials.append(m)
    o.visible_camera = False
    return o
# lamp shade up and to the right (as in the room photo), seen in the glass
emitter("shade", (4.0, 7.5, 9.0), (math.radians(-28), math.radians(18), 0), 2.6, 1.6, 9.0, (1.0, 0.82, 0.6))
# a window with light coming through, over to the left
for k in range(14):  # a window seen through half-open blinds
    emitter(f"slat{k}", (-5.5, 0.8 + k * 0.36, 11.0), (math.radians(-12), math.radians(-25), 0), 4.2, 0.2, 1.3, (0.85, 0.9, 1.0))
# the bright room behind the viewer, very faint
for name in ("lamp", "fill", "rim"):
    if name in bpy.data.objects: bpy.data.objects[name].hide_render = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0, 0, 0, 1)

scene.render.film_transparent = False
scene.render.resolution_x, scene.render.resolution_y = GW // 2, GH // 2
cam_data.ortho_scale = GH * S
scene.view_settings.view_transform = "Standard"; scene.view_settings.look = "None"
raw = os.path.join(OUT, "glass-raw.png")
scene.render.filepath = raw
bpy.ops.render.render(write_still=True)

# reflections -> white light with alpha = brightness (normal blending, no blend modes needed in the page)
img = bpy.data.images.load(raw)
pix = list(img.pixels)
out = []
for i in range(0, len(pix), 4):
    r, g, b = pix[i], pix[i + 1], pix[i + 2]
    lum = max(r, g, b)
    if lum > 1e-4:
        out += [min(r / lum, 1), min(g / lum, 1), min(b / lum, 1), min(lum * 0.9, 0.85)]
    else:
        out += [1, 1, 1, 0]
res = bpy.data.images.new("glass", img.size[0], img.size[1], alpha=True)
res.pixels = out
res.filepath_raw = os.path.join(OUT, "crt-glass.png"); res.file_format = "PNG"; res.save()
print("WROTE", res.filepath_raw)
