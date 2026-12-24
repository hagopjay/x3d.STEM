import numpy as np
from mathutils import Matrix
from stage import camera, case, ease, fog, orbit, sky

# colour where a block is barely touched, colour where it is full, opacity per unit when full
LOOK = {
    "membrane": ((0.10, 0.22, 0.42), (0.45, 0.72, 1.00), 4.5),
    "reticulum": ((0.02, 0.25, 0.28), (0.20, 0.95, 0.85), 4.2),
    "nucleus": ((0.10, 0.06, 0.40), (0.36, 0.28, 1.00), 1.5),
    "mitochondria": ((0.80, 0.22, 0.03), (1.00, 0.62, 0.18), 16.0),
    "golgi": ((0.70, 0.05, 0.30), (1.00, 0.35, 0.62), 16.0),
    "digestion": ((0.20, 0.55, 0.08), (0.78, 1.00, 0.35), 11.0),
}


class Piece:
    title, line = "Inside one immune cell", "FIB-SEM of a macrophage: six organelle fields, 17 million measured blocks"
    scale = 0.094  # units per micrometre: the cell is about 37 across

    def build(self, parts=tuple(LOOK)):
        d, self.about = case("cell")
        sky()
        step = [s / 1000 * self.scale for s in self.about["voxel_nm"]]
        self.turn = Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))  # the dish lies flat, the cell bulges up
        self.carriers = []
        for part in parts:
            low, high, thick = LOOK[part]
            values = d[part].astype(np.float32)
            o = fog(part, values, step, [(0, low), (1, high)], thick, top=18.0)
            o.matrix_world = self.turn
            self.carriers.append({"object": part, "kind": "volume", "truth": values, "step": step, "turn": self.turn})
        self.cam = camera(50)
        self.pose(0.5)

    def tune(self, c):
        """Volumes that only glow need no bounces, and a plain march through them has no noise to hide."""
        c.samples, c.max_bounces, c.volume_biased, c.volume_step_rate = 4, 0, True, 3.0

    def pose(self, t):
        orbit(self.cam, 5.0 - 1.9 * ease(t), -35 + 75 * t, 60 - 34 * ease(t), (0.05 * ease(t), -0.05 * ease(t), 0.02))
