"""Adeno-associated virus 2, the shell that carries gene therapies: PDB 1LP3, one protein and 60 rotations.

The surface is the protein's own atoms blurred to about 7 angstroms and contoured once. The other 59 copies are the
file's symmetry operations, so X3D needs one mesh and 60 Transforms.
"""

import gzip
import shlex

import numpy as np
from common import fetch, save, witness
from scipy.ndimage import gaussian_filter
from skimage.measure import marching_cubes

URL = "https://pdbsnapshots.s3.amazonaws.com/20260101/pub/pdb/data/structures/divided/mmCIF/lp/1lp3.cif.gz"


def table(lines, prefix):
    """The rows of one mmCIF loop as dictionaries."""
    i = next(k for k, line in enumerate(lines) if line.startswith(prefix + "."))
    names = []
    while lines[i].startswith(prefix + "."):
        names.append(lines[i].split(".")[1].split()[0])
        i += 1
    rows, cells = [], []
    while not lines[i].startswith(("#", "loop_")):
        cells += shlex.split(lines[i]) if "'" in lines[i] or '"' in lines[i] else lines[i].split()
        while len(cells) >= len(names):
            rows.append(dict(zip(names, cells[: len(names)])))
            cells = cells[len(names) :]
        i += 1
    return rows


def main():
    path, sha = fetch(URL)
    with gzip.open(path, "rt") as f:
        lines = f.read().splitlines()
    atoms = [a for a in table(lines, "_atom_site") if a["group_PDB"] == "ATOM"]
    xyz = np.array([[float(a["Cartn_" + c]) for c in "xyz"] for a in atoms])
    ops = [
        (
            np.array([[float(o[f"matrix[{r}][{c}]"]) for c in (1, 2, 3)] for r in (1, 2, 3)]),
            np.array([float(o[f"vector[{r}]"]) for r in (1, 2, 3)]),
        )
        for o in table(lines, "_pdbx_struct_oper_list")
        if o["id"].isdigit()
    ]
    turns, shifts = np.array([m for m, _ in ops]), np.array([v for _, v in ops])

    step, sigma = 2.2, 2.6
    lo = xyz.min(0) - 14
    shape = np.ceil((xyz.max(0) + 14 - lo) / step).astype(int)
    grid = np.histogramdd(xyz, bins=shape, range=[(lo[k], lo[k] + shape[k] * step) for k in range(3)])[0]
    field = gaussian_filter(grid.astype(np.float32), sigma / step)
    verts, faces, _, _ = marching_cubes(field, 0.22 * field.max())
    verts = verts * step + lo + step / 2
    faces = faces[:, ::-1]
    a, b, c = verts[faces[:, 0]], verts[faces[:, 1]], verts[faces[:, 2]]
    volume = float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6)
    if volume < 0:
        faces, volume = faces[:, ::-1], -volume

    products = np.einsum("aij,bjk->abik", turns, turns).reshape(-1, 3, 3)
    closure = max(np.abs(turns - p).max((1, 2)).min() for p in products)
    whole = np.concatenate([xyz @ m.T + v for m, v in ops])
    inside = np.linalg.norm(whole, axis=1)
    save(
        "capsid",
        {
            "verts": verts.astype(np.float32),
            "faces": faces.astype(np.int32),
            "turns": turns,
            "shifts": shifts,
            "atoms": xyz.astype(np.float32),
        },
        {
            "title": "The virus that carries gene therapy",
            "source": "Protein Data Bank entry 1LP3, adeno-associated virus 2 capsid, X-ray diffraction",
            "url": URL,
            "source_sha256": sha,
            "licence": "CC0 1.0 (wwPDB archive)",
            "cite": "Xie et al., PNAS 99, 10405 (2002)",
            "units": "angstrom",
            "atoms_in_shell": len(whole),
            "outer_diameter_nm": round(2 * float(np.percentile(inside, 99.9)) / 10, 2),
            "display": "Atoms blurred with a 2.6 angstrom Gaussian and contoured at 22 percent of the peak; colour is distance from the centre.",
        },
        [
            witness("copies", len(ops), "equals", 60, "an icosahedral shell with one protein per asymmetric unit"),
            witness("rotations_are_rigid", np.abs(np.linalg.det(turns) - 1).max(), "at most", 2e-5, "determinant 1"),
            witness("group_closes", closure, "at most", 2e-5, "every product of two of the rotations is one of the 60"),
            witness("diameter_nm", 2 * np.percentile(inside, 99.9) / 10, "at least", 24, "AAV is about 26 nm across"),
            witness("diameter_nm_max", 2 * np.percentile(inside, 99.9) / 10, "at most", 30, "the same, from above"),
        ],
    )


if __name__ == "__main__":
    main()
