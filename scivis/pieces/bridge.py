import numpy as np
from scipy.ndimage import zoom
from skimage.measure import marching_cubes
from stage import camera, case, ease, material, mesh, orbit, ramp, sky, studio

STEEL = [(0.0, (0.62, 0.20, 0.10)), (0.5, (0.93, 0.47, 0.20)), (1.0, (0.99, 0.80, 0.52))]


class Piece:
    title, line = "A bridge that finds its own shape", "same steel, 41 times stiffer than spreading it evenly"
    scale = 1 / 38.0

    def surface(self, step, finer=2):
        quarter = self.density[step].astype(np.float32) / 255
        half = np.concatenate([quarter[::-1], quarter], 0)  # the ends move to both sides, mid-span to the middle
        half = np.concatenate([quarter, quarter[::-1]], 0) if self.middle_is_last else half
        whole = np.concatenate([half[:, :, ::-1], half], 2)
        if finer > 1:
            whole = np.clip(zoom(whole, finer, order=1, grid_mode=True, mode="nearest"), 0, 1)
        v, f, _, _ = marching_cubes(np.pad(whole, 1), 0.5)
        v = (v - 0.5) / finer - np.array(whole.shape) / finer / 2 * [1, 0, 1]
        return np.stack([v[:, 0], -v[:, 2], v[:, 1]], 1), f[:, ::-1]

    def place(self, v):
        return np.asarray(v) * self.scale - [0, 0, 0.46]

    def build(self, sides=6, finer=2, steps=None):
        d, self.about = case("bridge")
        self.density, self.middle_is_last = d["density"], False
        sky(top=(0.05, 0.06, 0.085), bottom=(0.008, 0.009, 0.013))
        studio(1.7)
        self.steps = list(range(len(self.density))) if steps is None else list(steps)
        steel = material("Steel", metallic=0.55, roughness=0.34, coat=0.3, vertex=True)
        self.pages = {}
        for s in self.steps:
            v, f = self.surface(s, finer)
            self.pages[s] = mesh(f"Bridge_{s:02d}", self.place(v), f, colors=ramp(v[:, 2] / 38, STEEL), mat=steel)
        mesh("Floor", np.array([[-9, -9, 0], [9, -9, 0], [9, 9, 0], [-9, 9, 0]]) + [0, 0, -0.47], [[0, 1, 2, 3]], mat=material("Floor", (0.10, 0.11, 0.14), roughness=0.22))
        self.cam = camera(50)
        last = self.steps[-1]
        self.carriers = [{"object": f"Bridge_{last:02d}", "kind": "mesh", "truth": self.place(self.surface(last, finer)[0])}]
        self.pose(1.0)

    def show(self, step):
        for s, o in self.pages.items():
            o.hide_render = o.hide_viewport = s != step
        self.now = step

    def pose(self, t):
        n = len(self.steps)
        self.show(self.steps[min(int(n * np.clip(t / 0.72, 0, 1) ** 1.5), n - 1)])
        orbit(self.cam, 5.9 - 1.0 * ease(t), -38 + 62 * t, 9 + 8 * t, (0, 0, 0.0))
