"""Carry any scientific Blender file into X3D and back, and say exactly what made it.

  python port.py <in> <out> [--iso 0.5] [--receipt out.json]      needs X3D_BLENDER_IO=<checkout of x3d-blender-io>

In:  .blend .x3d .glb .gltf .ply .stl .obj .usd .usdc .usda .usdz .abc, and with pyvista also .vtk .vtp .vtu .vts .vti .vtr
Out: .x3d .blend .glb

Most science in Blender now lives in geometry nodes, where the picture is made of instances, curves, point clouds and
volumes that no object in the file holds. `flatten` turns what Blender actually evaluated into plain objects first: one
mesh for each distinct shape and one object for each copy, which X3D writes as DEF and USE. Points stay points, curves
without thickness become lines, and a volume becomes its isosurface, named as such in the receipt.

Files from other people are opened with their scripts switched off.
"""

import argparse
import json
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
IO = os.path.expanduser(os.environ.get("X3D_BLENDER_IO", "~/x3d-blender-io"))
LIMIT = 2e-5  # largest allowed gap, as a share of the model's size
VTK = (".vtk", ".vtp", ".vtu", ".vts", ".vti", ".vtr")


def addon():
    if not hasattr(bpy.types, "EXPORT_SCENE_OT_x3d"):
        sys.path.insert(0, IO)
        import source

        source.register()


def vtk(path):
    import pyvista

    skin = pyvista.read(path).extract_surface().triangulate()
    data = bpy.data.meshes.new(os.path.splitext(os.path.basename(path))[0])
    data.from_pydata(np.asarray(skin.points, float).tolist(), [], np.asarray(skin.faces).reshape(-1, 4)[:, 1:].tolist())
    for name, values in skin.point_data.items():
        if np.ndim(values) == 1 and not name.startswith("vtk"):
            data.attributes.new(name[:60], "FLOAT", "POINT").data.foreach_set("value", np.asarray(values, np.float32))
    bpy.context.scene.collection.objects.link(bpy.data.objects.new(data.name, data))


def load(path):
    path, kind = os.path.abspath(path), os.path.splitext(path)[1].lower()
    if kind == ".blend":
        bpy.ops.wm.open_mainfile(filepath=path, load_ui=False, use_scripts=False)
        return
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if kind == ".x3d":
        addon()
        bpy.ops.import_scene.x3d(filepath=path)
    elif kind in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=path)
    elif kind in (".ply", ".stl", ".obj"):
        getattr(bpy.ops.wm, kind[1:] + "_import")(filepath=path)
    elif kind.startswith(".usd"):
        bpy.ops.wm.usd_import(filepath=path)
    elif kind == ".abc":
        bpy.ops.wm.alembic_import(filepath=path)
    elif kind in VTK:
        vtk(path)
    else:
        raise SystemExit(f"{path}: this reads .blend .x3d .glb .gltf .ply .stl .obj .usd* .abc and VTK files")


def points(positions, colors, name):
    data = bpy.data.meshes.new(name)
    data.from_pydata(positions.tolist(), [], [])
    if colors is not None:
        data.color_attributes.new("Color", "FLOAT_COLOR", "POINT").data.foreach_set("color", colors.astype(np.float32).ravel())
    return data


def lines(curves, name):
    """Evaluated curves without a profile, as an edges-only mesh: X3D's LineSet."""
    at = np.empty(len(curves.points) * 3, np.float32)
    curves.points.foreach_get("position", at)
    edges = []
    for c in curves.curves:
        first, n = c.first_point_index, c.points_length
        edges += [(i, i + 1) for i in range(first, first + n - 1)]
    data = bpy.data.meshes.new(name)
    data.from_pydata(at.reshape(-1, 3).tolist(), edges, [])
    return data


def cloud(data, name):
    at = np.empty(len(data.points) * 3, np.float32)
    data.points.foreach_get("co", at)
    tint = next((a for a in data.attributes if a.domain == "POINT" and a.data_type in ("FLOAT_COLOR", "BYTE_COLOR")), None)
    colors = None
    if tint:
        colors = np.empty(len(data.points) * 4, np.float32)
        tint.data.foreach_get("color", colors)
        colors = colors.reshape(-1, 4)
    return points(at.reshape(-1, 3), colors, name)


def skins(iso):
    """An isosurface object beside everything that evaluates to a volume, whether a file or a node tree made it."""
    deps, foggy = bpy.context.evaluated_depsgraph_get(), []
    for o in bpy.context.scene.objects:
        if o.type in ("VOLUME", "MESH", "CURVE", "CURVES", "POINTCLOUD") and o.visible_get():
            made = o.evaluated_get(deps).evaluated_geometry()
            if made.volume is not None:
                foggy.append(o)
    for o in foggy:
        tree = bpy.data.node_groups.new("Isosurface", "GeometryNodeTree")
        tree.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        info, skin, out = (tree.nodes.new(n) for n in ("GeometryNodeObjectInfo", "GeometryNodeVolumeToMesh", "NodeGroupOutput"))
        info.inputs["Object"].default_value = o
        skin.inputs["Threshold"].default_value = iso
        tree.links.new(info.outputs["Geometry"], skin.inputs["Volume"])
        tree.links.new(skin.outputs["Mesh"], out.inputs[0])
        name = o.name + "_isosurface"
        surface = bpy.data.objects.new(name, bpy.data.meshes.new(name))
        bpy.context.scene.collection.objects.link(surface)
        surface.matrix_world = o.matrix_world
        surface.modifiers.new("Isosurface", "NODES").node_group = tree
        for slot in o.material_slots:
            if slot.material:
                surface.data.materials.append(slot.material)
    bpy.context.view_layer.update()
    return [o.name for o in foggy]


def flatten(iso=0.5):
    """Replace the scene by plain objects holding what Blender evaluated. Returns a report of what became what."""
    report = {"shapes": 0, "copies": 0, "points": 0, "lines": 0, "volumes_as_isosurface": skins(iso), "left_out": {}, "cameras": 0, "lights": 0}
    deps = bpy.context.evaluated_depsgraph_get()
    shapes, plan = {}, []
    for i in deps.object_instances:
        o, kind = i.object, i.object.type
        if not i.show_self or (kind in ("CAMERA", "LIGHT") and i.is_instance):
            continue
        if kind in ("CAMERA", "LIGHT"):
            plan.append((o.original.name, None, i.matrix_world.copy()))
            report["cameras" if kind == "CAMERA" else "lights"] += 1
            continue
        if kind in ("EMPTY", "ARMATURE", "LATTICE", "VOLUME"):
            continue
        key = (kind, o.data.as_pointer() if o.data else 0)
        if key not in shapes:
            name = o.name
            if kind == "POINTCLOUD":
                data = cloud(o.data, name)
                report["points"] += len(data.vertices)
            elif kind == "CURVES":
                data = lines(o.data, name)
                report["lines"] += len(o.data.curves)
            else:
                try:
                    data = bpy.data.meshes.new_from_object(o)
                except RuntimeError:
                    data = None
                if kind == "CURVE" and (data is None or not len(data.vertices)):
                    made = o.original.evaluated_get(deps).evaluated_geometry()  # has to stay alive while it is read
                    bare = made.curves
                    if bare is not None and i.matrix_world == o.original.matrix_world:
                        data = lines(bare, name)
                        report["lines"] += len(bare.curves)
            if data is not None and not len(data.vertices):
                data = None
            if data is None and kind != "MESH":
                report["left_out"][kind.lower()] = report["left_out"].get(kind.lower(), 0) + 1
            if data is not None and not data.materials:
                for s in o.material_slots:
                    if s.material:
                        data.materials.append(s.material.original)
            shapes[key] = data
            report["shapes"] += data is not None
        if shapes[key] is not None:
            plan.append((o.name, shapes[key], i.matrix_world.copy()))
            report["copies"] += 1
    keep = {name for name, data, _ in plan if data is None}
    for o in list(bpy.data.objects):
        if o.name not in keep:
            bpy.data.objects.remove(o)
    for name, data, m in plan:
        if data is None:
            bpy.data.objects[name].parent = None
            bpy.data.objects[name].matrix_world = m
            continue
        o = bpy.data.objects.new(name, data)
        bpy.context.scene.collection.objects.link(o)
        o.matrix_world = m
    bpy.context.view_layer.update()
    return report


def geometry():
    """Every point in the scene in world space, counting each copy."""
    out = []
    for o in bpy.context.scene.objects:
        if o.type == "MESH" and len(o.data.vertices):
            co = np.empty(len(o.data.vertices) * 3, np.float32)
            o.data.vertices.foreach_get("co", co)
            m = np.array(o.matrix_world)
            out.append(co.reshape(-1, 3).astype(float) @ m[:3, :3].T + m[:3, 3])
    return np.concatenate(out) if out else np.zeros((0, 3))


def write(path):
    path = os.path.abspath(path)
    kind = os.path.splitext(path)[1].lower()
    if kind == ".x3d":
        addon()
        bpy.ops.export_scene.x3d(filepath=path, x3d_version="X3D40", use_animation=False, use_normals=True, use_visible=True, use_receipt=False)
    elif kind == ".blend":
        bpy.ops.wm.save_as_mainfile(filepath=path, compress=True, copy=True)
    elif kind == ".glb":
        bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_mesh_edges=True, use_mesh_vertices=True)
    else:
        raise SystemExit(f"{path}: this writes .x3d .blend and .glb")


def apart(a, b):
    """The largest distance from a point of either set to the other set, as a share of the size of `a`."""
    if not len(a) or not len(b):
        return float("inf")
    size = np.linalg.norm(np.ptp(a, axis=0)) or 1.0
    return float(max(cKDTree(b).query(a)[0].max(), cKDTree(a).query(b)[0].max()) / size)


def port(source, target, iso=0.5):
    load(source)
    report = flatten(iso)
    before = geometry()
    if not len(before):
        raise SystemExit(f"{source}: no geometry that X3D can hold")
    write(target)
    load(target)
    flatten(iso)
    after = geometry()
    report |= {
        "from": os.path.basename(source),
        "to": os.path.basename(target),
        "megabytes": round(os.path.getsize(target) / 1e6, 3),
        "points_before": len(before),
        "points_after": len(after),
        "largest_gap": apart(before, after),
        "limit": LIMIT,
        "blender": bpy.app.version_string,
    }
    report["pass"] = bool(report["largest_gap"] <= LIMIT and not report["left_out"])
    return report


def specimen(path):
    """A small .blend with everything that usually gets lost: node instances, node points, bare curves and a volume."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    tree = bpy.data.node_groups.new("Specimen", "GeometryNodeTree")
    tree.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    add, link = tree.nodes.new, tree.links.new
    grid, ball, copies, join, out = (add(n) for n in ("GeometryNodeMeshGrid", "GeometryNodeMeshIcoSphere", "GeometryNodeInstanceOnPoints", "GeometryNodeJoinGeometry", "NodeGroupOutput"))
    grid.inputs["Vertices X"].default_value = grid.inputs["Vertices Y"].default_value = 5
    ball.inputs["Radius"].default_value = 0.05
    ball.inputs["Subdivisions"].default_value = 2
    link(grid.outputs["Mesh"], copies.inputs["Points"])
    link(ball.outputs["Mesh"], copies.inputs["Instance"])
    loose, up, spiral = add("GeometryNodePoints"), add("FunctionNodeRandomValue"), add("GeometryNodeCurveSpiral")
    loose.inputs["Count"].default_value = 200
    up.data_type = "FLOAT_VECTOR"
    link(next(s for s in up.outputs if s.enabled), loose.inputs["Position"])
    for made in (copies.outputs["Instances"], loose.outputs[0], spiral.outputs["Curve"]):
        link(made, join.inputs["Geometry"])
    link(join.outputs["Geometry"], out.inputs[0])
    host = bpy.data.objects.new("Nodes", bpy.data.meshes.new("Nodes"))
    bpy.context.scene.collection.objects.link(host)
    host.modifiers.new("Specimen", "NODES").node_group = tree
    host.matrix_world = Matrix.Translation((0.3, -0.2, 0.1))
    fog = bpy.data.node_groups.new("Fog", "GeometryNodeTree")
    fog.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    cube, end = fog.nodes.new("GeometryNodeVolumeCube"), fog.nodes.new("NodeGroupOutput")
    fog.links.new(cube.outputs[0], end.inputs[0])
    host = bpy.data.objects.new("Fog", bpy.data.meshes.new("Fog"))
    bpy.context.scene.collection.objects.link(host)
    host.modifiers.new("Fog", "NODES").node_group = fog
    host.location = (4, 0, 0)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(path))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("source")
    p.add_argument("target")
    p.add_argument("--iso", type=float, default=0.5, help="threshold for volumes")
    p.add_argument("--receipt", help="also write the report here")
    a = p.parse_args(argv)
    if os.path.abspath(a.source) == os.path.abspath(a.target):
        raise SystemExit("the two files are the same")
    report = port(a.source, a.target, a.iso)
    if a.receipt:
        with open(a.receipt, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=1)
            f.write("\n")
    print(json.dumps(report, indent=1))
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
