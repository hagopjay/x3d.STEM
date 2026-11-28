"""Blenderize an OBrian mesh scene: import the X3D with x3d-blender-io, light and shade it, render Cycles stills.

Run:  python render_obrian.py SCENE.x3d OUTDIR TAG [--shots hero,equator,tongue] [--res 1600x900] [--spp 64] [--roundtrip out.x3d] [--save out.blend]
Needs the `bpy` pip wheel (tested: bpy 5.3.0, CPython 3.13) and a checkout of x3d-blender-io (X3D_BLENDER_IO=.../source).
Blender world axes: X3D (x, y, z) -> Blender (x, -z, y) (the add-on's axis conversion), so north is +Y and up is +Z.
"""
import argparse, json, math, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, mathutils
import _addon

ap = argparse.ArgumentParser()
ap.add_argument("scene"); ap.add_argument("outdir"); ap.add_argument("tag")
ap.add_argument("--shots", default="hero,equator,tongue"); ap.add_argument("--res", default="1600x900"); ap.add_argument("--spp", type=int, default=64)
ap.add_argument("--roundtrip"); ap.add_argument("--save"); ap.add_argument("--threads", type=int, default=3)
a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:])

_addon.load_addon()
import x3dio.import_x3d as imp
from bpy_extras.io_utils import axis_conversion

bpy.ops.wm.read_factory_settings(use_empty=True)
t0 = time.time()
imp.load(bpy.context, a.scene, global_matrix=axis_conversion(from_forward="-Z", from_up="Y").to_4x4())
log = {"scene": os.path.basename(a.scene), "blender": bpy.app.version_string, "import_s": round(time.time() - t0, 2),
       "objects": {o.name: o.type for o in bpy.data.objects}}
sc = bpy.context.scene
for o in list(bpy.data.objects):                       # drop the importer's own cameras/lights: we light and frame it ourselves
    if o.type in ("CAMERA", "LIGHT"): bpy.data.objects.remove(o)

def mat(name, build):
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial"); build(nt, out); return m

def vcol_mat(name, rough=.35, alpha=1.0, emit=.25, metallic=0.0, spec=.5):
    def b(nt, out):
        vc = nt.nodes.new("ShaderNodeVertexColor"); vc.layer_name = "ColorPerCorner"
        p = nt.nodes.new("ShaderNodeBsdfPrincipled"); p.inputs["Roughness"].default_value = rough; p.inputs["Alpha"].default_value = alpha
        p.inputs["Metallic"].default_value = metallic; p.inputs["Emission Strength"].default_value = emit
        nt.links.new(vc.outputs["Color"], p.inputs["Base Color"]); nt.links.new(vc.outputs["Color"], p.inputs["Emission Color"]); nt.links.new(p.outputs["BSDF"], out.inputs["Surface"])
    return mat(name, b)

def solid_mat(name, rgb, rough=.4, alpha=1.0, emit=0.0, trans=0.0, ior=1.33):
    def b(nt, out):
        p = nt.nodes.new("ShaderNodeBsdfPrincipled"); p.inputs["Base Color"].default_value = (*rgb, 1); p.inputs["Roughness"].default_value = rough
        p.inputs["Alpha"].default_value = alpha; p.inputs["Emission Color"].default_value = (*rgb, 1); p.inputs["Emission Strength"].default_value = emit
        p.inputs["Transmission Weight"].default_value = trans; p.inputs["IOR"].default_value = ior
        nt.links.new(p.outputs["BSDF"], out.inputs["Surface"])
    return mat(name, b)

def emit_mat(name, rgb, strength=4.0):
    def b(nt, out):
        e = nt.nodes.new("ShaderNodeEmission"); e.inputs["Color"].default_value = (*rgb, 1); e.inputs["Strength"].default_value = strength
        nt.links.new(e.outputs["Emission"], out.inputs["Surface"])
    return mat(name, b)

def assign(o, m):
    o.data.materials.clear(); o.data.materials.append(m)

for o in bpy.data.objects:
    n = o.name.split(".")[0]
    if o.type == "MESH":
        for p in o.data.polygons: p.use_smooth = n in ("F_D20", "F_SST", "warm28", "pos2", "neg2")
        if n == "F_SST": assign(o, vcol_mat("OB_SST", rough=.55, alpha=.96, emit=.55))
        elif n == "F_D20": assign(o, vcol_mat("OB_D20", rough=.22, emit=.18, metallic=.15))
        elif n == "F_SEC": assign(o, vcol_mat("OB_SEC", rough=.5, emit=.9))
        elif n == "Land": assign(o, solid_mat("OB_Land", (.07, .09, .05), rough=.85))
        elif n == "warm28": assign(o, solid_mat("OB_warm28", (1, .55, .08), rough=.12, alpha=.42, emit=.9))
        elif n == "pos2": assign(o, solid_mat("OB_pos2", (.9, .12, .08), rough=.15, alpha=.5, emit=.6))
        elif n == "neg2": assign(o, solid_mat("OB_neg2", (.08, .3, .95), rough=.15, alpha=.5, emit=.6))
    elif o.type == "CURVE":
        o.data.bevel_depth = .014 if n == "Coast" else .03; o.data.bevel_resolution = 1
        assign(o, emit_mat("OB_line_" + n, (1, .86, .1) if n == "Nino34Box" else (.95, .97, .9), 3.5 if n == "Nino34Box" else 1.6))
        if n == "F_SEC": o.data.bevel_depth = .02

# ---- world, floor, lights
w = bpy.data.worlds.new("OB_World"); sc.world = w; w.use_nodes = True; nt = w.node_tree; nt.nodes.clear()
bgn = nt.nodes.new("ShaderNodeBackground"); out = nt.nodes.new("ShaderNodeOutputWorld")
tc = nt.nodes.new("ShaderNodeTexCoord"); gr = nt.nodes.new("ShaderNodeTexGradient"); gr.gradient_type = "LINEAR"; ramp = nt.nodes.new("ShaderNodeValToRGB")
sep = nt.nodes.new("ShaderNodeSeparateXYZ"); nt.links.new(tc.outputs["Generated"], sep.inputs[0]); nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
ramp.color_ramp.elements[0].color = (.004, .008, .02, 1); ramp.color_ramp.elements[1].color = (.03, .07, .16, 1)
nt.links.new(ramp.outputs["Color"], bgn.inputs["Color"]); bgn.inputs["Strength"].default_value = 1.0; nt.links.new(bgn.outputs["Background"], out.inputs["Surface"])

bpy.ops.mesh.primitive_plane_add(size=240, location=(0, 0, -3.55)); fl = bpy.context.active_object; fl.name = "OB_Floor"
assign(fl, solid_mat("OB_FloorMat", (.012, .02, .035), rough=.18))

def area(name, loc, target, power, size, rgb=(1, 1, 1)):
    d = bpy.data.lights.new(name, "AREA"); d.energy = power; d.size = size; d.color = rgb; o = bpy.data.objects.new(name, d); sc.collection.objects.link(o)
    o.location = loc; o.rotation_euler = (mathutils.Vector(target) - mathutils.Vector(loc)).to_track_quat("-Z", "Y").to_euler(); return o
area("Key", (-14, -26, 22), (0, 0, -1), 6500, 22, (1, .95, .88))
area("Rim", (18, 24, 12), (0, 0, -1), 9000, 16, (.6, .75, 1))
area("Under", (0, -10, -3.2 - 9), (0, 0, -1.5), 1800, 30, (.5, .7, 1))

def cam_at(name, x3d_pos, x3d_target, lens=35):
    c = bpy.data.cameras.new(name); c.lens = lens; c.sensor_width = 36; o = bpy.data.objects.new(name, c); sc.collection.objects.link(o)
    bp = lambda p: mathutils.Vector((p[0], -p[2], p[1]))
    o.location = bp(x3d_pos); o.rotation_euler = (bp(x3d_target) - bp(x3d_pos)).to_track_quat("-Z", "Y").to_euler(); return o

SHOTS = {"hero": ((0, 21, 27), (0, -1.0, 0), 33), "equator": ((0, -1.45, 46), (0, -1.45, 0), 50), "tongue": ((10, 9.5, 13), (7, -.6, 0), 36),
         "slab": ((15, 3.4, 24), (-2, -.4, 0), 30), "west": ((-17, 7, 11), (-9, -.9, 0), 38), "top": ((0, 36, .01), (0, 0, 0), 30)}
W, H = map(int, a.res.split("x")); sc.render.resolution_x, sc.render.resolution_y = W, H; sc.render.resolution_percentage = 100
sc.render.engine = "CYCLES"; cy = sc.cycles; cy.samples = a.spp; cy.use_denoising = True; cy.denoiser = "OPENIMAGEDENOISE"; cy.device = "CPU"; cy.max_bounces = 8; cy.transparent_max_bounces = 12
sc.render.threads_mode = "FIXED"; sc.render.threads = a.threads; sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "None"; sc.view_settings.exposure = -.2
sc.render.image_settings.file_format = "PNG"; sc.render.film_transparent = False
os.makedirs(a.outdir, exist_ok=True); log["renders"] = {}
for s in a.shots.split(","):
    # the equator view looks from the south through the SST map and the front of the slab: hide those layers for it
    hide = {"equator": ["F_SST", "F_D20", "warm28", "pos2", "neg2", "Land", "Coast", "Nino34Box"]}.get(s, [])
    for o in bpy.data.objects:
        if o.type != "CAMERA": o.hide_render = o.name.split(".")[0] in hide
    for o in bpy.data.objects:
        if o.name.split(".")[0] == "F_SST": o.data.materials[0].node_tree.nodes["Principled BSDF"].inputs["Alpha"].default_value = .45 if s == "slab" else .96
    c = cam_at("cam_" + s, *SHOTS[s][:2], lens=SHOTS[s][2]); sc.camera = c
    p = os.path.join(a.outdir, f"{a.tag}-{s}.png"); sc.render.filepath = p; t1 = time.time(); bpy.ops.render.render(write_still=True)
    log["renders"][s] = {"file": os.path.basename(p), "seconds": round(time.time() - t1, 1), "res": [W, H], "spp": a.spp}; print("rendered", s, log["renders"][s], flush=True)
if a.save: bpy.ops.wm.save_as_mainfile(filepath=a.save, compress=True)
if a.roundtrip:
    for o in bpy.data.objects: o.hide_render = False
    import x3dio.export_x3d as ex
    for o in list(bpy.data.objects):
        if o.name.startswith("cam_") or o.name in ("Key", "Rim", "Under", "OB_Floor"): bpy.data.objects.remove(o)
    r = ex.save(bpy.context, a.roundtrip, use_selection=False, x3d_version="X3D40", global_matrix=axis_conversion(to_forward="-Z", to_up="Y").to_4x4())
    log["roundtrip"] = {"file": os.path.basename(a.roundtrip), "result": str(r), "bytes": os.path.getsize(a.roundtrip) if os.path.exists(a.roundtrip) else None}
json.dump(log, open(os.path.join(a.outdir, f"{a.tag}-render-log.json"), "w"), indent=1)
