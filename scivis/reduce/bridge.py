"""A bridge that finds its own shape: 3D topology optimisation (SIMP) with an optimality-criteria update.

A quarter of the span is solved and mirrored twice. The deck carries an even load, the ends stand on supports, and the
solver may keep only a small share of the material. Everything is computed here.
"""

import numpy as np
from common import save, witness
from scipy.ndimage import convolve
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import splu

NX, NY, NZ = 60, 38, 8  # half span, height, half width, in cubes
SHARE, POWER, RADIUS, STEPS = 0.085, 3.0, 1.6, 60


def stiffness(nu=0.3):
    """8-node brick, unit cube, unit Young's modulus, 2x2x2 Gauss points."""
    corner = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0], [0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1]]) * 2 - 1
    D = np.diag([1 - nu] * 3 + [(1 - 2 * nu) / 2] * 3).astype(float)
    D[:3, :3] += nu - np.diag([nu] * 3)
    D /= (1 + nu) * (1 - 2 * nu)
    K = np.zeros((24, 24))
    for p in np.array(np.meshgrid(*[[-1, 1]] * 3)).reshape(3, -1).T / np.sqrt(3):
        g = np.array([[corner[a, k] * np.prod([1 + corner[a, m] * p[m] for m in range(3) if m != k]) / 8 for k in range(3)] for a in range(8)]) * 2
        B = np.zeros((6, 24))
        for a in range(8):
            x, y, z = g[a]
            B[:, 3 * a : 3 * a + 3] = [[x, 0, 0], [0, y, 0], [0, 0, z], [y, x, 0], [0, z, y], [z, 0, x]]
        K += B.T @ D @ B / 8
    return K


def main():
    node = np.arange((NX + 1) * (NY + 1) * (NZ + 1)).reshape(NX + 1, NY + 1, NZ + 1)
    i, j, k = np.meshgrid(range(NX), range(NY), range(NZ), indexing="ij")
    ends = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
    cells = np.stack([node[i + a, j + b, k + c].ravel() for a, b, c in ends], 1)
    dof = (cells[:, :, None] * 3 + np.arange(3)).reshape(len(cells), 24)
    KE = stiffness()
    n = node.size * 3
    rows, cols = np.repeat(dof, 24, 1).ravel(), np.tile(dof, (1, 24)).ravel()
    force = np.zeros(n)
    deck = node[:, 2, :]
    weight = np.outer(np.r_[0.5, np.ones(NX - 1), 0.5], np.r_[0.5, np.ones(NZ - 1), 0.5])
    force[deck.ravel() * 3 + 1] = -weight.ravel() / weight.sum()
    fixed = np.unique(np.r_[node[0].ravel() * 3, node[:, :, 0].ravel() * 3 + 2, (node[NX - 2 :, 0, :].ravel()[:, None] * 3 + np.arange(3)).ravel()])
    free = np.setdiff1d(np.arange(n), fixed)
    solid = np.zeros((NX, NY, NZ), bool)
    solid[:, :2, :] = True  # the road
    empty = np.zeros_like(solid)
    empty[:, 2:9, : NZ - 2] = True  # room for the traffic
    ball = np.array(np.meshgrid(*[range(-1, 2)] * 3, indexing="ij"))
    kernel = np.maximum(0, RADIUS - np.sqrt((ball**2).sum(0)))
    norm = convolve(np.ones(solid.shape), kernel, mode="constant")
    x = np.full(solid.shape, SHARE)
    u = np.zeros(n)
    kept, energy, residual, balance, used = [], [], 0.0, 0.0, []
    for step in range(STEPS):
        rho = convolve(x, kernel, mode="constant") / norm
        rho[solid], rho[empty] = 1.0, 1e-3
        E = 1e-6 + rho.ravel() ** POWER
        K = coo_matrix(((E[:, None] * KE.ravel()[None]).ravel(), (rows, cols)), shape=(n, n)).tocsr()[free][:, free]
        # a thin slab factors well, and a direct solve does not care that empty cubes are a million times softer
        sol = splu(K.tocsc(), permc_spec="MMD_AT_PLUS_A", diag_pivot_thresh=0.0, options={"SymmetricMode": True}).solve(force[free])
        u[free] = sol
        residual = max(residual, np.linalg.norm(K @ sol - force[free]) / np.linalg.norm(force))
        cell = np.einsum("ij,jk,ik->i", u[dof], KE, u[dof])
        total = float((E * cell).sum())
        balance = max(balance, abs(total - force @ u) / total)
        energy.append(total)
        used.append(float(rho[~solid].mean()))
        print(f"step {step}: {total:.3f}", flush=True)
        kept.append(np.round(rho * 255).astype(np.uint8))
        slope = -POWER * rho ** (POWER - 1) * cell.reshape(rho.shape)
        slope[solid | empty] = 0
        slope = convolve(slope / norm, kernel, mode="constant")
        lo, hi, limit = 0.0, 1e9, 0.2
        while hi - lo > 1e-6 * (hi + lo):
            mid = (lo + hi) / 2
            new = np.clip(x * np.sqrt(-slope / mid), np.maximum(x - limit, 1e-3), np.minimum(x + limit, 1))
            lo, hi = (mid, hi) if new[~solid].mean() > SHARE else (lo, mid)
        x = new
    cube = np.array(kept)
    grey = float(((cube[-1] > 64) & (cube[-1] < 192)).mean())
    save(
        "bridge",
        {"density": cube, "compliance": np.array(energy)},
        {
            "title": "A bridge that finds its own shape",
            "source": "Computed here: SIMP topology optimisation, 8-node bricks, quarter model",
            "url": "https://doi.org/10.1007/s00158-010-0594-7",
            "licence": "original",
            "cite": "method after Andreassen et al., Structural and Multidisciplinary Optimization 43, 1 (2011)",
            "units": "dimensionless; one cube is one unit",
            "grid": [NX, NY, NZ],
            "material_share": SHARE,
            "steps": STEPS,
            "display": "Surface where density crosses one half. Mirrored across mid-span and centreline.",
        },
        [
            witness("equilibrium_residual", residual, "at most", 1e-6, "worst relative force imbalance over all steps"),
            witness("work_equals_energy", balance, "at most", 1e-5, "load times movement against stored strain energy"),
            witness("stiffer_than_even_spread", energy[0] / energy[-1], "at least", 3, "first design (material spread evenly) against last, same material"),
            witness("still_grey", grey, "at most", 0.12, "share of cubes that are neither solid nor empty at the end"),
        ],
    )
    print("compliance", [round(e, 2) for e in energy[::6]], "used", round(used[-1], 3))


if __name__ == "__main__":
    main()
