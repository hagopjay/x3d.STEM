"""The three Research Loom instruments as SciVis cases: the same functions, asked for more lines and more moments."""

import os
import sys

import numpy as np
from common import ROOT, save, witness

sys.path.insert(0, os.path.join(os.path.dirname(ROOT), "studies", "research-loom"))
from stemloom import flow, modes, tensor  # noqa: E402

URL = "https://github.com/hagopjay/x3d.STEM/tree/main/studies/research-loom"


def braids(tracers=220, duration=7.0, step=0.01, every=5):
    seeds = np.random.default_rng(58271).uniform(-np.pi, np.pi, (tracers, 3))
    _, path = flow.rk4(seeds, (1.0, 1.0, 1.0), duration, step)
    _, fine = flow.rk4(seeds, (1.0, 1.0, 1.0), duration, step / 2)
    h, q = 1e-5, np.random.default_rng(3).uniform(-3, 3, (500, 3))
    J = np.stack([(flow.velocity(q + h * e) - flow.velocity(q - h * e)) / (2 * h) for e in np.eye(3)], 1)  # [n][d/dx_i][u_j]
    curl = np.stack([J[:, 1, 2] - J[:, 2, 1], J[:, 2, 0] - J[:, 0, 2], J[:, 0, 1] - J[:, 1, 0]], 1)
    points = path[::every]
    save(
        "flow",
        {"paths": points.transpose(1, 0, 2).astype(np.float32), "speed": np.linalg.norm(flow.velocity(points), axis=-1).T.astype(np.float32)},
        {
            "title": "A still current, a tangled path",
            "source": "Research Loom, Flow Loom: the ABC flow, integrated by stemloom.flow.rk4",
            "url": URL,
            "licence": "original",
            "cite": "Dombre et al., Journal of Fluid Mechanics 167, 353 (1986)",
            "units": "dimensionless",
            "tracers": tracers,
            "display": "The velocity field repeats every 2 pi; the paths are drawn unwrapped. Colour is speed.",
        },
        [
            witness("divergence", np.abs(np.trace(J, axis1=1, axis2=2)).max(), "at most", 1e-9, "the fluid is neither made nor lost"),
            witness("curl_is_velocity", np.abs(curl - flow.velocity(q)).max(), "at most", 1e-9, "the ABC flow turns everywhere along itself"),
            witness("half_step_change", np.linalg.norm(path - fine[::2], axis=-1).max(), "at most", 1e-6, "farthest any tracer moves when the time step is halved"),
        ],
    )


def drum(moments=96, n=72):
    _, lx, lz, parts = modes._configuration("beats")
    x, z = np.meshgrid(np.linspace(0, lx, n + 1), np.linspace(0, lz, n + 1), indexing="ij")
    omega = [modes.angular_frequency(m, k, lx, lz) for m, k, _, _ in parts]
    times = np.linspace(0, 6 * 2 * np.pi / np.mean(omega), moments, endpoint=False)
    rows = [modes.evaluate_field(x, z, t, lx, lz, parts) for t in times]
    u = np.array([r[0] for r in rows])
    wave = max(np.abs(r[4] - r[5]).max() for r in rows)
    saved = 0.0
    for frame in modes.build_case("beats")["frames"]:  # the packets of the published bank
        want = np.array(frame["meshes"][0]["positions"])[:, 1] / modes.HEIGHT_SCALE
        side = int(round(len(want) ** 0.5))
        gx, gz = np.meshgrid(np.linspace(0, lx, side), np.linspace(0, lz, side))  # the bank runs along x first
        saved = max(saved, np.abs(modes.evaluate_field(gx, gz, frame["time"], lx, lz, parts)[0].ravel() - want).max())
    save(
        "drum",
        {"x": x.astype(np.float32), "z": z.astype(np.float32), "u": u.astype(np.float32), "times": times},
        {
            "title": "Two notes on one drum",
            "source": "Research Loom, Resonance Loom: exact modes of a rectangular membrane, stemloom.modes.evaluate_field",
            "url": URL,
            "licence": "original",
            "cite": "Russell, Penn State, Rectangular Membrane Modes",
            "units": "normalized length and time",
            "frequencies": omega,
            "sides": [lx, lz],
            "display": "Height is stretched 9 times against the sides. Colour is displacement.",
        },
        [
            witness("wave_equation", wave, "at most", 1e-12, "acceleration equals curvature at every sample"),
            witness("edges_stay_put", np.abs(np.concatenate([u[:, [0, -1]].ravel(), u[:, :, [0, -1]].ravel()])).max(), "at most", 1e-15, "the rim is clamped"),
            witness("published_bank", saved, "at most", 1e-12, "same heights as the twelve saved states of modes-beats"),
        ],
    )


def cloud():
    case = tensor.build_case("mixture")
    m = case["measurements"]
    data, mean, basis = np.array(m["observations"]), np.array(m["sample_mean"]), np.array(m["principal_basis_columns"])
    values = np.array(m["eigenvalues"])
    d2 = np.array(m["mahalanobis_squared"])
    again = np.einsum("ij,jk,ik->i", data - mean, np.linalg.inv(np.cov(data.T)), data - mean)
    save(
        "cloud",
        {"points": data.astype(np.float32), "mean": mean, "basis": basis, "values": values, "d2": d2, "group": np.array(m["group_labels"])},
        {
            "title": "What an average hides",
            "source": "Research Loom, Tensor Loom: 360 observations from two clusters and one fitted ellipsoid",
            "url": URL,
            "licence": "original",
            "cite": "NIST/SEMATECH e-Handbook of Statistical Methods, 6.5.4",
            "units": "arbitrary length",
            "display": "The ellipsoid grows with the nominal Gaussian probability, which is not time.",
        },
        [
            witness("distances_again", np.abs(d2 - again).max(), "at most", 1e-9, "Mahalanobis distances from numpy's own covariance"),
            witness("mean_distance", d2.mean(), "at most", 3.0, "their mean is 3 (n - 1) / n in three dimensions"),
            witness("loom_witnesses", all(w["pass"] for w in case["witnesses"]), "equals", 1, "all witnesses of the Loom's own case"),
        ],
    )


if __name__ == "__main__":
    braids()
    drum()
    cloud()
