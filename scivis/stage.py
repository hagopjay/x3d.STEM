"""Bench tools shared by the pieces: meshes, tubes, dots and materials from arrays, one lighting style, one camera.

Pieces work in Blender's frame (Z up, right-handed). Colours are given in sRGB, stored linear.
"""

import colorsys
import json
import os

import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
CASES = os.path.join(HERE, "cases")


def case(name):
    """(arrays, description) of a reduced case."""
    with np.load(os.path.join(CASES, name + ".npz")) as z:
        arrays = {k: z[k] for k in z.files}
    path = os.path.join(CASES, name + ".json")
    about = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            about = json.load(f)
    return arrays, about


def linear(c):
    c = np.asarray(c, float)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def ramp(values, stops):
    """sRGB colours along a list of (position, (r, g, b)) stops."""
    at = [s[0] for s in stops]
    return np.stack([np.interp(values, at, [s[1][k] for s in stops]) for k in range(3)], -1)


def hues(turns, saturation=0.72, value=1.0):
    return np.array([colorsys.hsv_to_rgb(t % 1, saturation, value) for t in np.asarray(turns, float).ravel()])


def clear():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    return bpy.context.scene


def material(name, color=(0.8, 0.8, 0.8), metallic=0.0, roughness=0.45, glow=0.0, alpha=1.0, vertex=False, coat=0.0):
    """A Principled material; `vertex` takes the colour from the mesh attribute Color, `glow` lets it shine."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    rgba = (*linear(color), 1.0)
    b.inputs["Base Color"].default_value = rgba
    b.inputs["Metallic"].default_value, b.inputs["Roughness"].default_value = metallic, roughness
    b.inputs["Coat Weight"].default_value, b.inputs["Coat Roughness"].default_value = coat, 0.12
    b.inputs["Alpha"].default_value = alpha
    b.inputs["Emission Color"].default_value, b.inputs["Emission Strength"].default_value = rgba, glow
    if vertex:
        a = m.node_tree.nodes.new("ShaderNodeVertexColor")
        a.layer_name = "Color"
        m.node_tree.links.new(a.outputs["Color"], b.inputs["Base Color"])
        if glow:
            m.node_tree.links.new(a.outputs["Color"], b.inputs["Emission Color"])
    return m


def mesh(name, verts, faces=(), edges=(), colors=None, mat=None, smooth=True, link=True):
    """A mesh object from arrays; `colors` is sRGB per vertex. Faces are an (n, 3) or (n, 4) array."""
    verts, faces, edges = np.asarray(verts, np.float32), np.asarray(faces, np.int32), np.asarray(edges, np.int32)
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(verts))
    me.vertices.foreach_set("co", verts.ravel())
    if len(edges):
        me.edges.add(len(edges))
        me.edges.foreach_set("vertices", edges.ravel())
    if len(faces):
        k = faces.shape[1]
        me.loops.add(faces.size)
        me.loops.foreach_set("vertex_index", faces.ravel())
        me.polygons.add(len(faces))
        me.polygons.foreach_set("loop_start", np.arange(0, faces.size, k, dtype=np.int32))
        me.polygons.foreach_set("use_smooth", np.full(len(faces), smooth))
    me.update(calc_edges=True)
    if colors is not None:
        paint(me, colors)
    if mat is not None:
        me.materials.append(mat)
    o = bpy.data.objects.new(name, me)
    if link:
        bpy.context.scene.collection.objects.link(o)
    return o


def paint(me, colors):
    a = me.color_attributes.get("Color") or me.color_attributes.new("Color", "FLOAT_COLOR", "POINT")
    a.data.foreach_set("color", np.c_[linear(colors), np.ones(len(colors))].astype(np.float32).ravel())
    me.color_attributes.active_color = a


def tube(paths, radius, sides=6, closed=False):
    """Vertices, quads and the index of the path point each vertex belongs to, for tubes along polylines.

    Frames are carried along the line by the smallest turn, so tubes do not twist. `radius` is a number or one per point.
    """
    verts, faces, owner, base, seen = [], [], [], 0, 0
    ring = np.linspace(0, 2 * np.pi, sides, endpoint=False)
    for p in paths:
        p = np.asarray(p, float)
        n = len(p)
        r = np.broadcast_to(np.asarray(radius[seen : seen + n] if np.ndim(radius) else radius, float), n)
        t = np.roll(p, -1, 0) - np.roll(p, 1, 0) if closed else np.gradient(p, axis=0)
        t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-12)
        u = np.empty_like(p)
        a = np.eye(3)[np.abs(t[0]).argmin()]
        u[0] = np.cross(t[0], a)
        u[0] /= np.linalg.norm(u[0])
        for i in range(1, n):
            v = u[i - 1] - t[i] * (u[i - 1] @ t[i])
            u[i] = v / max(np.linalg.norm(v), 1e-9)
        w = np.cross(t, u)
        if closed:  # spread the angle that is left over when the frame comes home
            home = u[-1] - t[0] * (u[-1] @ t[0])
            slip = np.arctan2(home @ w[0], home @ u[0])
            turn = -slip * np.arange(n) / n
            u, w = u * np.cos(turn)[:, None] + w * np.sin(turn)[:, None], w * np.cos(turn)[:, None] - u * np.sin(turn)[:, None]
        verts.append((p[:, None] + r[:, None, None] * (np.cos(ring)[None, :, None] * u[:, None] + np.sin(ring)[None, :, None] * w[:, None])).reshape(-1, 3))
        i = np.arange(n if closed else n - 1)[:, None]
        s = np.arange(sides)[None]
        j, q = (i + 1) % n, (s + 1) % sides
        faces.append(np.stack(np.broadcast_arrays(i * sides + s, i * sides + q, j * sides + q, j * sides + s), -1).reshape(-1, 4) + base)
        owner.append(np.repeat(np.arange(seen, seen + n), sides))
        base += n * sides
        seen += n
    return np.concatenate(verts), np.concatenate(faces), np.concatenate(owner)


def ball(detail=2):
    """An icosphere of radius 1: (vertices, triangles)."""
    import bmesh

    b = bmesh.new()
    bmesh.ops.create_icosphere(b, subdivisions=detail, radius=1)
    v = np.array([p.co for p in b.verts])
    f = np.array([[p.index for p in t.verts] for t in b.faces])
    b.free()
    return v, f


def dots(name, points, radius, colors, mat, detail=1):
    """Small spheres in one mesh. The points stay readable as the mean of each run of vertices."""
    v, f = ball(detail)
    points = np.asarray(points, float)
    r = np.broadcast_to(np.asarray(radius, float), len(points))
    verts = (points[:, None] + r[:, None, None] * v[None]).reshape(-1, 3)
    faces = (f[None] + np.arange(len(points))[:, None, None] * len(v)).reshape(-1, 3)
    return mesh(name, verts, faces, colors=np.repeat(np.asarray(colors), len(v), 0), mat=mat)


def grids():
    """The volume half of x3d-blender-io, which builds a Blender grid from numbers and reads one back."""
    import importlib
    import sys

    folder = os.path.expanduser(os.environ.get("X3D_BLENDER_IO", "~/x3d-blender-io"))
    if not os.path.exists(os.path.join(folder, "source", "volume_bridge.py")):
        raise SystemExit("volumes need X3D_BLENDER_IO=<a checkout of x3d-blender-io that has source/volume_bridge.py>")
    if folder not in sys.path:
        sys.path.insert(0, folder)
    return importlib.import_module("source.volume_bridge")


def fog(name, values, spacing, stops, thick, top=None):
    """A density as a real volume: values[z, y, x], one colour ramp (sRGB stops) and an opacity per unit length at `top`."""
    g, field = grids(), np.linspace(0, 1, 256)
    top = float(values.max()) if top is None else top
    mat = g.material_for(name, name, field * top, linear(ramp(field, stops)), field * thick)
    return g.build(name, values, spacing, name, material=mat)


def yup(v):
    """Blender to X3D: (x, y, z) -> (x, z, -y)."""
    v = np.asarray(v)
    return np.stack([v[..., 0], v[..., 2], -v[..., 1]], -1)


def zup(v):
    """X3D to Blender: (x, y, z) -> (x, -z, y)."""
    v = np.asarray(v)
    return np.stack([v[..., 0], -v[..., 2], v[..., 1]], -1)


# -- light and camera


def sky(top=(0.03, 0.045, 0.085), bottom=(0.004, 0.005, 0.010), strength=1.0):
    """A quiet gradient, darker below."""
    w = bpy.data.worlds.new("Sky")
    bpy.context.scene.world = w
    w.use_nodes = True
    t = w.node_tree
    n = {k: t.nodes.new(k) for k in ("ShaderNodeTexCoord", "ShaderNodeSeparateXYZ", "ShaderNodeMapRange", "ShaderNodeMix")}
    mix, span = n["ShaderNodeMix"], n["ShaderNodeMapRange"]
    mix.data_type = "RGBA"
    span.inputs["From Min"].default_value, span.inputs["From Max"].default_value = -0.5, 0.8
    t.links.new(n["ShaderNodeTexCoord"].outputs["Generated"], n["ShaderNodeSeparateXYZ"].inputs[0])
    t.links.new(n["ShaderNodeSeparateXYZ"].outputs["Z"], span.inputs["Value"])
    t.links.new(span.outputs["Result"], mix.inputs["Factor"])
    a, b = [s for s in mix.inputs if s.type == "RGBA"]
    a.default_value, b.default_value = (*bottom, 1), (*top, 1)
    out = next(s for s in mix.outputs if s.type == "RGBA")
    t.links.new(out, t.nodes["Background"].inputs["Color"])
    t.nodes["Background"].inputs["Strength"].default_value = strength


def lamp(name, at, look, watts, size, color=(1, 1, 1)):
    d = bpy.data.lights.new(name, "AREA")
    d.energy, d.size, d.color = watts, size, linear(color)
    o = bpy.data.objects.new(name, d)
    o["x3d_arsenal_skip"] = True
    bpy.context.scene.collection.objects.link(o)
    o.matrix_world = Matrix.Translation(at) @ (Vector(look) - Vector(at)).to_track_quat("-Z", "Y").to_matrix().to_4x4()
    return o


def studio(size=1.0, key=0.45, warm=(1.0, 0.86, 0.70), cool=(0.55, 0.72, 1.0)):
    """Warm key, cool rim, soft fill, for a subject of radius `size` at the origin."""
    s = size
    lamp("Key", (3.2 * s, -3.6 * s, 4.2 * s), (0, 0, 0), 900 * s * s * key, 2.6 * s, warm)
    lamp("Rim", (-3.8 * s, 3.4 * s, 2.6 * s), (0, 0, 0), 1100 * s * s * key, 2.0 * s, cool)
    lamp("Fill", (-3.0 * s, -4.4 * s, 0.6 * s), (0, 0, 0), 160 * s * s * key, 4.0 * s, cool)


def camera(lens=50.0):
    c = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
    c.data.lens, c.data.clip_start, c.data.clip_end = lens, 0.01, 1000
    bpy.context.scene.collection.objects.link(c)
    bpy.context.scene.camera = c
    return c


def aim(c, eye, look, roll=0.0):
    q = (Vector(look) - Vector(eye)).to_track_quat("-Z", "Y")
    c.matrix_world = Matrix.Translation(eye) @ q.to_matrix().to_4x4() @ Matrix.Rotation(roll, 4, "Z")


def orbit(c, distance, azimuth, height, look=(0, 0, 0)):
    """Camera on a circle: azimuth in degrees from -Y, height in degrees above the horizon."""
    a, h = np.radians(azimuth), np.radians(height)
    aim(c, np.add(look, distance * np.array([np.sin(a) * np.cos(h), -np.cos(a) * np.cos(h), np.sin(h)])), look)


def ease(t, a=0.0, b=1.0):
    """0 before a, 1 after b, smooth between."""
    x = np.clip((np.asarray(t, float) - a) / (b - a), 0, 1)
    return x * x * x * (x * (6 * x - 15) + 10)
