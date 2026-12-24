import numpy as np
from stage import camera, case, ease, material, mesh, orbit, ramp, sky, studio, tube

SPEED = [(0.0, (0.24, 0.10, 0.48)), (0.25, (0.14, 0.38, 0.77)), (0.5, (0.09, 0.70, 0.70)), (0.75, (0.55, 0.88, 0.47)), (1.0, (0.99, 0.82, 0.27))]


class Piece:
    title, line = "A still current, a tangled path", "Flow Loom: 220 tracers in a field that never changes"
    scale, thick = 0.21, 0.011

    def build(self, sides=6, every=1):
        d, self.about = case("flow")
        sky()
        studio(1.7, key=0.35)
        paths = d["paths"][:, ::every].astype(float)
        paths = np.stack([paths[..., 0], -paths[..., 2], paths[..., 1]], -1) * self.scale
        self.n = paths.shape[1]
        v, f, owner = tube(paths, self.thick, sides)
        self.v, self.centre, self.along = v, paths.reshape(-1, 3)[owner], (owner % self.n) / (self.n - 1)
        colors = ramp(d["speed"][:, ::every].ravel() / 2.4, SPEED)[owner]
        self.o = mesh("Paths", v, f, colors=colors, mat=material("Light", roughness=0.35, glow=0.45, vertex=True))
        self.cam = camera(50)
        self.carriers = [{"object": "Paths", "kind": "mesh", "truth": v}]
        self.pose(1.0)

    def pose(self, t):
        head = 0.04 + 1.0 * ease(t, -0.15, 0.95)
        gap = head - self.along
        size = np.where(gap < 0, 0.0, np.minimum(1, 0.35 + 6 * gap)) + 1.5 * np.exp(-((gap / 0.012) ** 2)) * (gap >= -0.01) * (head < 1.0)
        now = self.centre + (self.v - self.centre) * size[:, None]
        self.o.data.vertices.foreach_set("co", now.astype(np.float32).ravel())
        self.carriers[0]["truth"] = now
        self.o.data.update()
        orbit(self.cam, 7.6 - 2.2 * ease(t), 10 + 80 * t, 24 - 10 * t)
