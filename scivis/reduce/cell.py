"""One whole immune cell as six fields: the organelles of a macrophage, imaged by FIB-SEM at Janelia (jrc_macrophage-2).

The labels are read at 64 x 64 x 54 nm and counted in blocks of 3 x 2 x 3, so every voxel here says how many of its 18
source voxels belong to the organelle. Nothing is contoured and nothing is smoothed.
"""

import gzip
import hashlib
import itertools
import json
import struct
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from common import fetch, save, witness

BASE = "https://janelia-cosem-datasets.s3.amazonaws.com/jrc_macrophage-2/jrc_macrophage-2.n5/labels/"
PARTS = {"membrane": ["pm"], "reticulum": ["er"], "nucleus": ["nucleus"], "mitochondria": ["mito"], "golgi": ["golgi"], "digestion": ["endo", "lyso"]}
BLOCK = (3, 2, 3)  # z, y, x


def labels(name, level="s4"):
    """(array[z, y, x], voxel size in nm along z, y, x, sha256 over its blocks) of one N5 label volume."""
    root = f"{BASE}{name}_seg/{level}/"
    with open(fetch(root + "attributes.json")[0], encoding="utf-8") as f:
        a = json.load(f)
    size, block = a["dimensions"], a["blockSize"]
    out, kind = np.zeros(size[::-1], a["dataType"]), np.dtype(a["dataType"]).newbyteorder(">")

    def one(at):
        try:
            with urllib.request.urlopen(root + "/".join(map(str, at)), timeout=120) as r:
                raw = r.read()
        except urllib.error.HTTPError as e:
            if e.code in (403, 404):  # N5 leaves empty blocks out
                return ""
            raise
        mode, axes = struct.unpack(">HH", raw[:4])
        if (mode, axes) != (0, 3):
            raise ValueError(f"{name}: block {at} is not a plain 3D block")
        n = struct.unpack(">3I", raw[4:16])
        data = np.frombuffer(gzip.decompress(raw[16:]), kind).reshape(n[::-1])
        o = [i * b for i, b in zip(at, block)]
        view = out[o[2] : o[2] + n[2], o[1] : o[1] + n[1], o[0] : o[0] + n[0]]
        view[...] = data[: view.shape[0], : view.shape[1], : view.shape[2]]
        return hashlib.sha256(raw).hexdigest()

    with ThreadPoolExecutor(8) as pool:
        marks = list(pool.map(one, itertools.product(*[range(-(-n // b)) for n, b in zip(size, block)])))
    return out, a["transform"]["scale"], hashlib.sha256("".join(marks).encode()).hexdigest()


def count(mask):
    d, h, w = (n // b for n, b in zip(mask.shape, BLOCK))
    kept = mask[: d * BLOCK[0], : h * BLOCK[1], : w * BLOCK[2]]
    return kept.reshape(d, BLOCK[0], h, BLOCK[1], w, BLOCK[2]).sum((1, 3, 5)).astype(np.uint8)


def main():
    masks, marks, volumes = {}, {}, {}
    for part, names in PARTS.items():
        for n in names:
            a, scale, marks[n] = labels(n)
            masks[part] = masks.get(part, False) | (a > 0)
        volumes[part] = float(masks[part].sum() * np.prod(scale) / 1e9)
    finer = {}
    for part in ("nucleus", "mitochondria"):  # the same organelles at half the voxel size, a file of its own
        a, s, marks[PARTS[part][0] + ":s3"] = labels(PARTS[part][0], "s3")
        finer[part] = float((a > 0).sum() * np.prod(s) / 1e9)
    fields = {k: count(m) for k, m in masks.items()}
    lost = max(abs(int(f.sum()) - int(masks[k].sum())) / masks[k].sum() for k, f in fields.items())
    inside = masks["mitochondria"] & masks["nucleus"]
    names = [n for v in PARTS.values() for n in v]
    save(
        "cell",
        fields,
        {
            "title": "Inside one immune cell",
            "source": "A human macrophage (THP-1 line) by FIB-SEM with its organelles labelled by the COSEM networks, dataset jrc_macrophage-2 (OpenOrganelle, Janelia)",
            "url": BASE,
            "source_sha256": marks,
            "licence": "CC BY 4.0",
            "cite": "Heinrich et al., Nature 599, 141 (2021); Xu et al., Nature 599, 147 (2021)",
            "units": "source voxels per block, 0 to 18",
            "labels": names,
            "voxel_nm": [round(s * b, 4) for s, b in zip(scale, BLOCK)][::-1],
            "volume_um3": {k: round(v, 2) for k, v in volumes.items()},
            "display": "Colour and opacity follow the count. Colours tell the organelles apart; they are not in the data.",
        },
        [
            witness("counted", lost, "at most", 0.005, "share of labelled voxels lost at the edge that does not fill a block"),
            witness("nucleus-finer", abs(volumes["nucleus"] / finer["nucleus"] - 1), "at most", 0.05, "nucleus volume against the same label at half the voxel size"),
            witness("mito-finer", abs(volumes["mitochondria"] / finer["mitochondria"] - 1), "at most", 0.05, "mitochondria volume against the same label at half the voxel size"),
            witness("apart", inside.sum() / masks["mitochondria"].sum(), "at most", 0.01, "share of mitochondria that lie inside the nucleus, where there are none"),
        ],
    )


if __name__ == "__main__":
    main()
