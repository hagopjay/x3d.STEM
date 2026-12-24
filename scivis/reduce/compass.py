"""The fruit fly's compass: every EPG neuron of the hemibrain connectome, traced from electron microscopy.

  python compass.py            streams the 1.9 GB skeleton archive once and keeps the 46 neurons it needs
  python compass.py <folder>   uses a folder that already holds <bodyId>.csv or .swc and EB.obj, PB.obj, traced-neurons.csv
"""

import csv
import io
import os
import re
import sys
import tarfile
import urllib.request

import numpy as np
from common import save, witness

BASE = "https://storage.googleapis.com/hemibrain/v1.2/"
UNIT = 0.008  # micrometres per voxel
TWIG = 4.0  # micrometres: side branches shorter than this are left out of the drawing


def members(archive, wanted):
    """{name: bytes} for the wanted members of a remote .tar.gz, without storing the archive."""
    found = {}
    with urllib.request.urlopen(BASE + archive, timeout=120) as r, tarfile.open(fileobj=r, mode="r|gz") as t:
        for m in t:
            key = os.path.basename(m.name)
            if m.isfile() and wanted(key):
                found[key] = t.extractfile(m).read()
    return found


def gather(folder):
    if folder:
        read = {n: open(os.path.join(folder, n), "rb").read() for n in os.listdir(folder)}
        table = read["traced-neurons.csv"]
    else:
        table = members("exported-traced-adjacencies-v1.2.tar.gz", lambda n: n == "traced-neurons.csv")["traced-neurons.csv"]
        read = members("roi-meshes.tar.gz", lambda n: n in ("EB.obj", "PB.obj"))
    cells = {r["bodyId"]: r["instance"] for r in csv.DictReader(io.StringIO(table.decode())) if r["type"] == "EPG"}
    if not folder:
        read |= members("hemibrain-v1.2-skeletons.tar.gz", lambda n: n.split(".")[0] in cells)
    swc = {n.split(".")[0]: b for n, b in read.items() if n.split(".")[0] in cells}
    meshes = {n: obj(read[n + ".obj"]) for n in ("EB", "PB")}
    return cells, swc, {n: (v / 1000, f) for n, (v, f) in meshes.items()}  # these are in nanometres


def obj(data):
    v, f = [], []
    for line in data.decode().splitlines():
        if line.startswith("v "):
            v.append([float(c) for c in line.split()[1:4]])
        elif line.startswith("f "):
            f.append([int(c.split("/")[0]) - 1 for c in line.split()[1:4]])
    v, f = np.array(v), np.array(f)
    v, back = np.unique(v, axis=0, return_inverse=True)
    f = back.reshape(-1)[f]
    return v, f[(f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 0] != f[:, 2])]


def straighten(p, tolerance):
    """Ramer-Douglas-Peucker: indices of the points that keep the line within the tolerance."""
    keep, todo = {0, len(p) - 1}, [(0, len(p) - 1)]
    while todo:
        a, b = todo.pop()
        if b - a < 2:
            continue
        d, q = p[b] - p[a], p[a + 1 : b] - p[a]
        off = np.linalg.norm(q - np.outer(np.clip(q @ d / max(d @ d, 1e-12), 0, 1), d), axis=1)
        i = int(off.argmax())
        if off[i] > tolerance:
            keep.add(a + 1 + i)
            todo += [(a, a + 1 + i), (a + 1 + i, b)]
    return sorted(keep)


def branches(data):
    """Polylines of a skeleton from each tip to the longer branch it joins, longest first, short twigs left out."""
    rows = np.loadtxt(io.BytesIO(data), comments="#")
    index = {int(r[0]): k for k, r in enumerate(rows)}
    parent = np.array([index.get(int(r[6]), -1) for r in rows])
    xyz, radius = rows[:, 2:5] * UNIT, rows[:, 5] * UNIT
    children = [[] for _ in rows]
    for k, p in enumerate(parent):
        if p >= 0:
            children[p].append(k)
    order, stack = [], [k for k, p in enumerate(parent) if p < 0]
    while stack:
        k = stack.pop()
        order.append(k)
        stack += children[k]
    reach = np.zeros(len(rows))
    for k in reversed(order):
        if parent[k] >= 0:
            reach[parent[k]] = max(reach[parent[k]], reach[k] + np.linalg.norm(xyz[k] - xyz[parent[k]]))
    lines, todo = [], [(k, None) for k, p in enumerate(parent) if p < 0]
    while todo:
        k, joint = todo.pop()
        line = [joint] if joint is not None else []
        while k is not None:
            line.append(k)
            down = sorted(children[k], key=lambda c: -(reach[c] + np.linalg.norm(xyz[c] - xyz[k])))
            todo += [(c, k) for c in down[1:]]
            k = down[0] if down else None
        lines.append(line)
    cable = float(np.linalg.norm(xyz[parent >= 0] - xyz[parent[parent >= 0]], axis=1).sum())
    out = []
    for line in lines:
        p = xyz[line]
        if len(line) > 1 and np.linalg.norm(np.diff(p, axis=0), axis=1).sum() >= TWIG:
            keep = straighten(p, 0.2)
            out.append(np.c_[p[keep], np.maximum(radius[line][keep], 0.03)])
    return out, xyz, cable


def turn(a):
    return (np.asarray(a) + 180) % 360 - 180


def main(folder=None):
    cells, swc, roi = gather(folder)
    ring_v = roi["EB"][0]
    centre = ring_v.mean(0)
    axes = np.linalg.svd(ring_v - centre, full_matrices=False)[2]  # the ring's plane, then its axis
    points, starts, owner, wedge, label, cable = [], [], [], [], [], 0.0
    lo, hi = ring_v.min(0), ring_v.max(0)
    names = sorted(cells, key=lambda b: (cells[b][-2:], b))
    for n, body in enumerate(names):
        lines, xyz, length = branches(swc[body])
        cable += length
        inside = xyz[((xyz > lo) & (xyz < hi)).all(1)] - centre
        a = np.arctan2(inside @ axes[1], inside @ axes[0])
        wedge.append(np.degrees(np.angle(np.exp(1j * a).mean())))
        label.append(cells[body])
        for line in lines:
            starts.append(sum(map(len, points)))
            points.append(line)
            owner.append(n)
    wedge = np.array(wedge)
    side = np.array([re.search(r"_([LR])(\d)$", s).groups() for s in label])
    number, left = side[:, 1].astype(int), side[:, 0] == "L"
    # One glomerulus along the bridge is one eighth of a turn around the ring. Glomeruli are numbered outwards from the
    # middle on both sides, so walking along the bridge the numbers fall on one side and rise on the other.
    # Fitted: the direction of turn, and one offset per side.
    along = np.where(left, -number, number)
    fits = []
    for way in (1, -1):
        rest = np.empty(len(wedge))
        for s in (left, ~left):
            r = wedge[s] - way * 45.0 * along[s]
            rest[s] = turn(r - np.degrees(np.angle(np.exp(1j * np.radians(r)).mean())))
        fits.append(np.sqrt((rest**2).mean()))
    save(
        "compass",
        {
            "points": np.concatenate(points).astype(np.float32),
            "starts": np.array(starts, np.int32),
            "owner": np.array(owner, np.int32),
            "wedge": wedge.astype(np.float32),
            "eb_v": (roi["EB"][0]).astype(np.float32),
            "eb_f": roi["EB"][1].astype(np.int32),
            "pb_v": (roi["PB"][0]).astype(np.float32),
            "pb_f": roi["PB"][1].astype(np.int32),
            "axes": axes,
            "centre": centre,
        },
        {
            "title": "The compass inside a fly",
            "source": "Janelia hemibrain connectome v1.2: all 46 EPG neurons, ellipsoid body and protocerebral bridge",
            "url": BASE + "hemibrain-v1.2-skeletons.tar.gz",
            "licence": "CC BY 4.0",
            "cite": "Scheffer et al., eLife 9:e57443 (2020)",
            "units": "micrometres",
            "neurons": len(names),
            "bodies": names,
            "instances": label,
            "cable_mm": round(cable / 1000, 1),
            "display": f"Side branches under {TWIG:g} micrometres are left out. Hue is the direction each neuron stands for around the ring.",
        },
        [
            witness("neurons", len(names), "equals", 46, "EPG neurons in hemibrain v1.2"),
            witness("wedge_error_deg", min(fits), "at most", 22.5, "the neuron's label in the bridge predicts its place on the ring, to half a wedge"),
            witness("cable_mm", cable / 1000, "at least", 10, "total length of the traced cable"),
        ],
    )
    print("the wrong way round:", round(max(fits), 1), "degrees")


if __name__ == "__main__":
    main(*sys.argv[1:2])
