import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates, zoom
from stage import camera, case, ease, material, mesh, orbit, paint, ramp, sky, studio, tube

# strongest echo in dBZ -> colour
RAIN = [(0, (0.03, 0.06, 0.11)), (12, (0.03, 0.13, 0.27)), (24, (0.02, 0.40, 0.56)), (33, (0.12, 0.72, 0.62)), (39, (0.86, 0.86, 0.38)), (45, (0.98, 0.52, 0.14)), (51, (0.88, 0.13, 0.14)), (58, (1.0, 0.85, 0.95))]


class Piece:
    title, line = "Hurricane Harvey comes ashore", "33 raw radar scans, 25 to 26 August 2017: NOAA"
    scale, tall = 1 / 110.0, 0.62  # km; a 60 dBZ echo stands this high

    def relief(self, dbz):
        """Vertices for one field of echoes. Drawn height is rain intensity."""
        h = np.clip(dbz - 6, 0, 60) / 54
        return np.stack([self.x, self.y, h**1.35 * self.tall - 0.2], -1).reshape(-1, 3)

    def build(self, sides=6, finer=2):
        d, self.about = case("storm")
        coast, _ = case("coast")
        sky(top=(0.05, 0.08, 0.13), bottom=(0.006, 0.010, 0.018))
        studio(1.7, key=0.5)
        low = d["low_plus_10"].astype(np.float32) - 10
        self.fields = np.stack([zoom(gaussian_filter(np.maximum(f, 0), 0.75), finer, order=1) for f in low])
        n = self.fields.shape[1]
        half = self.about["grid"]["half_width_km"]
        axis = np.linspace(-half, half, n)
        focus = d["track_km"][self.about["landfall_scan"]] * 0.6
        self.x, self.y = np.meshgrid((axis - focus[0]) * self.scale, (axis - focus[1]) * self.scale, indexing="ij")
        i, j = np.meshgrid(np.arange(n - 1), np.arange(n - 1), indexing="ij")
        a = (i * n + j).ravel()
        self.faces = np.stack([a, a + n, a + n + 1, a + 1], 1)
        self.o = mesh("Rain", self.relief(self.fields[0]), self.faces, colors=np.zeros((n * n, 3)), mat=material("Echo", roughness=0.78, coat=0.0, vertex=True))
        ends = np.r_[coast["starts"][1:], len(coast["points"])]
        shore = []
        for s, e in zip(coast["starts"], ends):
            p = coast["points"][s:e]
            if len(p) > 2 and np.abs(p).max() < half + 12:
                p = p[(np.abs(p) < half - 1).all(1)]
                walk = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
                at = np.arange(0, walk[-1], 1.5)
                shore.append(np.stack([np.interp(at, walk, p[:, k]) for k in (0, 1)], 1))
        self.at = np.concatenate(shore)
        flat = [np.c_[(p - focus) * self.scale, np.zeros(len(p))] for p in shore]
        v, f, self.shore_owner = tube(flat, 0.0036, 4)
        self.shore = mesh("Coast", v, f, mat=material("Shore", (1.0, 0.93, 0.78), glow=1.2))
        self.flat, self.index = v, (self.at + half) / (2 * half) * (n - 1)
        self.cam = camera(45)
        self.carriers = [{"object": "Rain", "kind": "mesh", "truth": None}]
        self.moment(float(self.about["landfall_scan"]))
        self.pose(0.7)

    def moment(self, s):
        """The storm at scan number s; between two scans, their blend."""
        k = min(int(s), len(self.fields) - 2)
        f = self.fields[k] * (1 - (s - k)) + self.fields[k + 1] * (s - k)
        p = self.relief(f)
        self.o.data.vertices.foreach_set("co", p.astype(np.float32).ravel())
        paint(self.o.data, ramp(f.ravel(), RAIN))
        self.o.data.update()
        lift = map_coordinates(p[:, 2].reshape(f.shape), self.index.T, order=1, mode="nearest") + 0.008
        w = self.flat + np.c_[np.zeros((len(self.shore_owner), 2)), lift[self.shore_owner]]
        self.shore.data.vertices.foreach_set("co", w.astype(np.float32).ravel())
        self.shore.data.update()
        self.carriers[0]["truth"] = p

    def pose(self, t):
        self.moment(ease(t, -0.35, 1.35) * (len(self.fields) - 1))
        orbit(self.cam, 4.6 - 1.4 * ease(t), 30 - 58 * t, 44 - 14 * t, (0.0, 0.05 - 0.25 * (1 - ease(t)), -0.1))
