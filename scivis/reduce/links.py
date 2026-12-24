"""Hopf fibration: circles on nested tori, every two of them linked exactly once."""

import numpy as np
from common import save, witness


def fibre(theta, phi, n):
    """The fibre over the point (theta, phi) of the 2-sphere, projected from the 3-sphere to space."""
    t = np.linspace(0, 2 * np.pi, n, endpoint=False)
    a, b = np.cos(theta / 2) * np.exp(1j * (t + phi)), np.sin(theta / 2) * np.exp(1j * t)
    return np.stack([a.real, a.imag, b.real], 1) / (1 - b.imag)[:, None]


def linking(p, q):
    """Gauss's linking integral of two closed polygons, exact for polygons (Banchoff's sum of solid angles)."""
    a, b = p[:, None], np.roll(p, -1, 0)[:, None]
    c, d = q[None], np.roll(q, -1, 0)[None]
    r = [c - a, d - a, d - b, c - b]
    n = [np.cross(r[i], r[(i + 1) % 4]) for i in range(4)]
    n = [v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-300) for v in n]
    s = sum(np.arcsin(np.clip((n[i] * n[(i + 1) % 4]).sum(-1), -1, 1)) for i in range(4))
    sign = np.sign((np.cross(np.broadcast_to(d - c, r[0].shape), np.broadcast_to(b - a, r[0].shape)) * r[0]).sum(-1))
    return float((s * sign).sum() / (4 * np.pi))


def main(n=192):
    rows = [(np.radians(t), 2 * np.pi * k / m) for t, m in ((38, 12), (64, 18), (90, 26), (112, 30)) for k in range(m)]
    curves = np.array([fibre(t, p, n) for t, p in rows])
    rng = np.random.default_rng(7)
    pairs = [rng.choice(len(rows), 2, replace=False) for _ in range(60)]
    links = np.array([abs(linking(curves[i], curves[j])) for i, j in pairs])
    # each projected fibre is a round circle: distance of its points from their mean plane and mean radius
    out = 0.0
    for c in curves:
        x, y, z = c[0], c[n // 3], c[2 * n // 3]
        u, v = y - x, z - x
        w = np.cross(u, v)
        centre = x + (np.cross(w, u) * (v @ v) + np.cross(v, w) * (u @ u)) / (2 * (w @ w))
        r = np.linalg.norm(c - centre, axis=1)
        out = max(out, np.ptp(r) / r.mean(), np.abs((c - centre) @ w).max() / np.linalg.norm(w) / r.mean())
    save(
        "links",
        {"curves": curves.astype(np.float32), "base": np.array(rows, np.float32)},
        {
            "title": "Every circle links every other",
            "source": "Computed here: the Hopf fibration under stereographic projection",
            "url": "https://doi.org/10.1007/BF01457962",
            "licence": "original",
            "cite": "Hopf, Mathematische Annalen 104, 637 (1931)",
            "units": "dimensionless",
            "circles": len(rows),
            "display": "Tube radius is a drawing choice. Hue is the circle's longitude on the base sphere.",
        },
        [
            witness("linking_number_error", np.abs(links - 1).max(), "at most", 1e-9, "Gauss linking number of 60 random pairs is 1"),
            witness("not_round", out, "at most", 1e-9, "stereographic projection keeps circles round"),
        ],
    )


if __name__ == "__main__":
    main()
