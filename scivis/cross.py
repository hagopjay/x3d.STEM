"""Both ways across: a piece from Blender to X3D 4.0 and back, measured against the case it was built from.

  python cross.py [piece ...]        needs X3D_BLENDER_IO=<checkout of x3d-blender-io>

For every piece: build it in Blender, write live/<piece>.x3d with x3d-blender-io, empty Blender, read the file back, and
measure the geometry against the reduced case, not against what Blender remembers. Then write it again and compare the
two files' numbers. A deliberately moved vertex has to be caught, or the comparison itself is refused.
"""

import json
import os
import sys
import tempfile
import time

import bpy
import numpy as np
from lxml import etree
from mathutils import Matrix
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pieces  # noqa: E402
import stage  # noqa: E402

IO = os.path.expanduser(os.environ.get("X3D_BLENDER_IO", "~/x3d-blender-io"))
LIVE = os.path.join(HERE, "live")
LIGHT = {"capsid": {}, "compass": {"sides": 3}, "storm": {"finer": 1}, "bridge": {"finer": 2, "steps": [59]}, "links": {"sides": 5, "every": 2}, "flow": {"sides": 4, "every": 2}, "drum": {}, "cloud": {"detail": 1}, "cell": {}}
AT = {"capsid": 1.0, "compass": 0.6, "storm": 0.7, "bridge": 1.0, "links": 1.0, "flow": 1.0, "drum": 0.55, "cloud": 0.75, "cell": 0.4}
LAMPS = [((3.2, -3.6, 4.2), "1 0.9 0.78", 1.7), ((-3.8, 3.4, 2.6), "0.6 0.76 1", 1.5), ((-3.0, -4.4, 0.6), "0.7 0.82 1", 0.5)]
LIMIT = 2e-5  # of the piece's own size: five significant figures and binary32 on the way


def exporter():
    if not hasattr(bpy.types, "EXPORT_SCENE_OT_x3d"):
        sys.path.insert(0, IO)
        import source

        source.register()


def metadata(piece):
    """The case's origin as an X3D MetadataSet, in the custom property x3d-blender-io writes and reads."""
    a = piece.about
    quote = lambda v: '"' + str(v).replace("\\", "\\\\").replace('"', '\\"') + '"'  # noqa: E731
    text = lambda name, value: {"node": "MetadataString", "name": name, "value": quote(value)}  # noqa: E731
    rows = [text(k, a[k]) for k in ("title", "source", "url", "licence", "cite", "units", "display", "npz_sha256") if k in a]
    rows += [{"node": "MetadataDouble", "name": "witness:" + w["id"], "value": f"{w['observed']!r} {float(w['limit'])!r}"} for w in a["witnesses"]]
    return {"node": "MetadataSet", "name": "scivis", "reference": "https://github.com/hagopjay/x3d.STEM/tree/main/scivis", "value": rows}


def unlit(name):
    """Lines have no surface to light: an Emission shader crosses as UnlitMaterial, which the line colours then fill."""
    mat = bpy.data.materials.new(name)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    nodes.clear()
    light, out = nodes.new("ShaderNodeEmission"), nodes.new("ShaderNodeOutputMaterial")
    links.new(light.outputs[0], out.inputs[0])
    return mat


def lines_object(carrier):
    """Centrelines as an edges-only mesh, which crosses as a LineSet: the data without the drawn thickness."""
    at, edges, colors = [], [], []
    for p, owner in carrier["lines"]:
        n = sum(map(len, at))
        at.append(p)
        colors.append(np.tile(carrier["colors"][owner], (len(p), 1)))
        edges.append(np.stack([np.arange(len(p) - 1), np.arange(1, len(p))], 1) + n)
    carrier["truth"] = np.concatenate(at)
    return stage.mesh(carrier["object"], carrier["truth"], edges=np.concatenate(edges), colors=np.concatenate(colors), mat=unlit("Line"))


def geometry(collect=None):
    """All mesh points in the scene, collection instances included, in Blender's frame."""
    out, deps = [], bpy.context.evaluated_depsgraph_get()
    for i in deps.object_instances:
        o = i.object
        if o.type == "MESH" and len(o.data.vertices) and (collect is None or collect(o)):
            co = np.empty(len(o.data.vertices) * 3, np.float32)
            o.data.vertices.foreach_get("co", co)
            m = np.array(i.matrix_world)
            out.append(co.reshape(-1, 3).astype(float) @ m[:3, :3].T + m[:3, 3])
    return np.concatenate(out) if out else np.zeros((0, 3))


def gap(truth, found):
    """Largest distance from a true point to the nearest one found, as a share of the piece's size."""
    if not len(found):
        return float("inf")
    return float(cKDTree(found).query(truth)[0].max() / np.linalg.norm(np.ptp(truth, axis=0)))


def dress(path, piece):
    """What a browser needs and the studio kept in lamps: a background, three lights, and the shot's own camera."""
    c = piece.cam
    m = c.matrix_world
    axis, angle = (Matrix(((1, 0, 0), (0, 0, 1), (0, -1, 0))) @ m.to_3x3()).to_quaternion().to_axis_angle()
    row = lambda v: " ".join(f"{x:.6g}" for x in v)  # noqa: E731
    nodes = [
        ("NavigationInfo", {"type": '"EXAMINE" "ANY"', "headlight": "false"}),
        ("Background", {"skyColor": "0.010 0.014 0.024 0.020 0.030 0.052 0.035 0.052 0.095", "skyAngle": "1.2 1.9"}),
        (
            "Viewpoint",
            {
                "DEF": "Shot",
                "description": piece.title,
                "position": row(stage.yup(np.array(m.translation))),
                "orientation": row([*axis, angle]),
                "fieldOfView": f"{2 * np.arctan(np.tan(c.data.angle / 2) * 9 / 16):.5g}",
            },
        ),
    ]
    for at, color, power in LAMPS:
        nodes.append(("DirectionalLight", {"direction": row(-stage.yup(np.array(at))), "color": color, "intensity": f"{power:g}", "global": "true"}))
    tree = etree.parse(path)
    scene = tree.getroot().find("Scene")
    for old in scene.findall("Background"):
        scene.remove(old)
    for i, (tag, attributes) in enumerate(nodes):
        scene.insert(i, etree.Element(tag, attributes))
    tree.write(path, xml_declaration=True, encoding="UTF-8", doctype=tree.docinfo.doctype)


def write(path):
    done = bpy.ops.export_scene.x3d(filepath=path, x3d_version="X3D40", use_animation=False, use_normals=True, use_visible=True, use_receipt=False)
    if done != {"FINISHED"}:
        raise SystemExit(f"{path}: the exporter did not finish")


def read(path):
    stage.clear()
    if bpy.ops.import_scene.x3d(filepath=path) != {"FINISHED"}:
        raise SystemExit(f"{path}: the importer did not finish")
    bpy.context.view_layer.update()


def kept(want):
    """How many of the MetadataSet's members came back, name and value alike."""
    have = set()
    for o in bpy.data.objects:
        for key in ("x3d_metadata", "x3d_transform_metadata"):
            node = o.get(key)
            if node is not None and node.get("name") == want["name"]:
                have |= {(m.get("name"), m.get("value")) for m in node["value"]}
    same = lambda a, b: a == b or (a[0] == b[0] and a[0].startswith("witness:") and np.allclose([float(x) for x in a[1].split()], [float(x) for x in b[1].split()], rtol=1e-6))  # noqa: E731
    return sum(any(same((m["name"], m["value"]), h) for h in have) for m in want["value"])


def boxed(values):
    """The smallest box holding every voxel that is not zero, and where it starts: what a grid keeps of an array."""
    at = [np.flatnonzero(values.any(axis=a)) for a in ((1, 2), (0, 2), (0, 1))]
    cut = tuple(slice(i[0], i[-1] + 1) for i in at)
    return values[cut], [i[0] for i in at][::-1]


def voxels(carriers):
    """Every voxel of every field against the case: how many are checked, how many differ, how far the boxes moved."""
    grids, checked, wrong, moved = stage.grids(), 0, 0, 0.0
    for c in carriers:
        truth, first = boxed(c["truth"])
        shape = np.array(c["truth"].shape[::-1])
        corner = np.array(c["turn"])[:3, :3] @ ((np.array(first) - (shape - 1) / 2) * c["step"])
        size = np.linalg.norm(shape * c["step"])
        checked += truth.size
        o = next((o for o in bpy.data.objects if c["object"] in grids.grids_of(o)), None)
        if o is None:
            wrong, moved = wrong + truth.size, float("inf")
            continue
        found, start, _ = grids.read_grid(o, c["object"])
        if found.shape != truth.shape:
            wrong, moved = wrong + truth.size, float("inf")
            continue
        wrong += int((found != truth).sum())
        at = np.array(o.matrix_world @ grids.grids_of(o)[c["object"]])
        moved = max(moved, float(np.linalg.norm(at[:3, :3] @ start + at[:3, 3] - corner) / size))
    return checked, wrong, moved


def cross_volume(name):
    """The same trip for a piece whose data are densities: nothing is sampled, every voxel is compared."""
    was = time.time()
    stage.clear()
    piece = pieces.load(name)()
    piece.build(**LIGHT[name])
    piece.pose(AT[name])
    label = metadata(piece)
    bpy.data.objects[piece.carriers[0]["object"]]["x3d_metadata"] = label
    piece.cam.hide_viewport = piece.cam.hide_render = True
    bpy.context.view_layer.update()
    os.makedirs(LIVE, exist_ok=True)
    path = os.path.join(LIVE, name + ".x3d")
    write(path)
    dress(path, piece)
    read(path)
    checked, wrong, moved = voxels(piece.carriers)
    names = kept(label)
    with tempfile.TemporaryDirectory() as folder:
        again = os.path.join(folder, name + ".x3d")
        write(again)
        read(again)
        _, wrong_again, moved_again = voxels(piece.carriers)
    other = dict(piece.carriers[-1], truth=piece.carriers[-1]["truth"].copy())
    z, y, x = (i[len(i) // 2] for i in np.nonzero(other["truth"]))
    other["truth"][z, y, x] += 1
    row = {
        "piece": name,
        "file": f"live/{name}.x3d",
        "megabytes": round(os.path.getsize(path) / 1e6, 2),
        "voxels_checked": checked,
        "voxels_different": wrong,
        "voxels_different_second_trip": wrong_again,
        "largest_error": moved,
        "largest_error_second_trip": moved_again,
        "limit": LIMIT,
        "changed_voxel_caught": voxels([other])[1] == 1,
        "metadata_kept": f"{names} of {len(label['value'])}",
        "blender": bpy.app.version_string,
        "seconds": round(time.time() - was, 1),
    }
    row["pass"] = bool(not wrong and not wrong_again and max(moved, moved_again) <= LIMIT and row["changed_voxel_caught"] and names == len(label["value"]))
    print(json.dumps(row), flush=True)
    return row


def cross(name):
    if name == "cell":
        return cross_volume(name)
    was = time.time()
    stage.clear()
    piece = pieces.load(name)()
    piece.build(**LIGHT[name])
    piece.pose(AT[name])
    carrier = piece.carriers[0]
    if carrier["kind"] == "lines":
        lines_object(carrier)
        for o in [o for o in bpy.data.objects if o.name.startswith("Neuron_")]:
            bpy.data.objects.remove(o)
    truth = np.asarray(carrier["truth"], float)
    label = metadata(piece)
    named = carrier["object"] if isinstance(carrier["object"], list) else [carrier["object"]]
    bpy.data.objects[named[0]]["x3d_metadata"] = label
    for o in [o for o in bpy.data.objects if o.type == "LIGHT"]:
        bpy.data.objects.remove(o)
    cam = piece.cam
    cam.hide_viewport = cam.hide_render = True
    bpy.context.view_layer.update()
    os.makedirs(LIVE, exist_ok=True)
    path = os.path.join(LIVE, name + ".x3d")
    write(path)
    dress(path, piece)

    read(path)
    found = geometry()
    error = gap(truth, found)
    moved = truth.copy()
    moved[len(moved) // 3] += np.ptp(truth, axis=0) * 0.6
    caught = gap(moved, found) > 20 * LIMIT
    names = kept(label)
    with tempfile.TemporaryDirectory() as folder:
        again = os.path.join(folder, name + ".x3d")
        write(again)
        read(again)
        second = geometry()
        drift = gap(truth, second)
    row = {
        "piece": name,
        "file": f"live/{name}.x3d",
        "megabytes": round(os.path.getsize(path) / 1e6, 2),
        "points_checked": len(truth),
        "largest_error": error,
        "largest_error_second_trip": drift,
        "limit": LIMIT,
        "moved_point_caught": bool(caught),
        "metadata_kept": f"{names} of {len(label['value'])}",
        "blender": bpy.app.version_string,
        "seconds": round(time.time() - was, 1),
    }
    row["pass"] = bool(error <= LIMIT and drift <= LIMIT and caught and names == len(label["value"]))
    print(json.dumps(row), flush=True)
    return row


if __name__ == "__main__":
    exporter()
    rows = [cross(n) for n in (sys.argv[1:] or pieces.NAMES)]
    path = os.path.join(LIVE, "crossing.json")
    old = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else []
    keep = [r for r in old if r["piece"] not in {x["piece"] for x in rows}] + rows
    with open(path, "w", encoding="utf-8") as f:
        json.dump(sorted(keep, key=lambda r: pieces.NAMES.index(r["piece"])), f, indent=1)
        f.write("\n")
    sys.exit(not all(r["pass"] for r in rows))
