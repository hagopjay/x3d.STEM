import numpy as np
from scipy.stats import chi2
from stage import ball, camera, case, dots, ease, material, mesh, orbit, paint, sky, studio, zup

ONE, TWO, PLAIN = (0.99, 0.62, 0.24), (0.30, 0.82, 0.95), (0.80, 0.84, 0.92)


class Piece:
    title, line = "What an average hides", "Tensor Loom: one fitted ellipsoid, two real clusters"
    scale, size = 0.46, 0.024

    def build(self, sides=6, detail=2):
        d, self.about = case("cloud")
        sky()
        studio(1.7)
        self.group = d["group"]
        points = zup(d["points"].astype(float) - d["mean"]) * self.scale
        v, _ = ball(detail)
        self.per = len(v)
        truth = (points[:, None] + self.size * v[None]).reshape(-1, 3)
        self.o = dots("Observations", points, self.size, np.tile(PLAIN, (len(points), 1)), material("Pearl", roughness=0.3, coat=0.5, vertex=True), detail)
        v, f = ball(5)
        self.unit = zup(v @ (d["basis"] * np.sqrt(d["values"])).T) * self.scale
        self.shell = mesh("Ellipsoid", self.unit, f, mat=material("Bubble", (0.45, 0.80, 1.0), roughness=0.25, alpha=0.02))
        long = zup(d["basis"][:, 0])
        self.start = np.degrees(np.arctan2(long[0], -long[1]))
        self.cam = camera(50)
        self.carriers = [{"object": "Observations", "kind": "mesh", "truth": truth}]
        self.pose(1.0)

    def pose(self, t):
        p = 0.05 + 0.94 * ease(t, 0.0, 0.55)
        self.shell.data.vertices.foreach_set("co", (self.unit * np.sqrt(chi2.ppf(p, 3))).astype(np.float32).ravel())
        self.shell.data.update()
        k = ease(t, 0.45, 0.70)
        colors = (1 - k) * np.array(PLAIN) + k * np.where(self.group[:, None] == 0, ONE, TWO)
        paint(self.o.data, np.repeat(colors, self.per, 0))
        orbit(self.cam, 6.6 - 0.8 * ease(t), self.start + 92 * ease(t, 0.1, 0.95), 6 + 10 * t)
