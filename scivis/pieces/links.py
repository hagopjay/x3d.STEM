import numpy as np
from stage import camera, case, ease, hues, material, mesh, orbit, sky, studio, tube


class Piece:
    title, line = "Every circle links every other", "the Hopf fibration: linking number 1, for any pair"
    scale, thick = 0.50, 0.021

    def build(self, sides=10, every=1):
        d, self.about = case("links")
        sky()
        studio(1.7)
        base = d["base"]
        curves = d["curves"][:, ::every].astype(float) * self.scale
        paint = hues(base[:, 1] / (2 * np.pi), 0.62, 0.98)
        n = curves.shape[1]
        v, f, owner = tube(curves, self.thick, sides, closed=True)
        self.v, self.centre, self.owner = v, curves.reshape(-1, 3)[owner], owner // n
        rank = np.unique(base[:, 0], return_inverse=True)[1] / 3
        self.when = 0.55 * rank + 0.25 * base[:, 1] / (2 * np.pi)
        self.o = mesh("Fibres", v, f, colors=paint[self.owner], mat=material("Enamel", roughness=0.24, coat=0.8, vertex=True))
        self.cam = camera(50)
        self.carriers = [{"object": "Fibres", "kind": "mesh", "truth": v}]
        self.pose(1.0)

    def pose(self, t):
        grown = ease(t - self.when * 0.8, -0.14, 0.10)[self.owner]
        self.o.data.vertices.foreach_set("co", (self.centre + (self.v - self.centre) * grown[:, None]).astype(np.float32).ravel())
        self.o.data.update()
        orbit(self.cam, 7.4 - 1.5 * ease(t), 20 + 75 * t, 48 - 26 * t, (0, 0, -0.10 * ease(t)))
