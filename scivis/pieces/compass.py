import numpy as np
from stage import camera, case, ease, hues, material, mesh, orbit, sky, studio, tube


class Piece:
    title, line = "The compass inside a fly", "46 real neurons, 161 mm of traced wire: hemibrain"
    scale = 1 / 62.0  # micrometres

    def build(self, sides=5):
        d, self.about = case("compass")
        sky(top=(0.012, 0.02, 0.045), bottom=(0.002, 0.003, 0.008))
        studio(1.3, key=0.10)
        right, _, axis = d["axes"]
        up = np.cross(axis, right)
        if (d["pb_v"].mean(0) - d["centre"]) @ up < 0:
            right, up = -right, -up
        self.turn = np.stack([right, np.cross(up, right), up])  # rows: Blender x, y, z
        middle = d["centre"] + 0.38 * (d["pb_v"].mean(0) - d["centre"])
        place = lambda p: (p - middle) @ self.turn.T * self.scale  # noqa: E731
        ends = np.r_[d["starts"][1:], len(d["points"])]
        self.wedge = np.radians(d["wedge"])
        self.glow = []
        colors = hues(self.wedge / (2 * np.pi), 0.86)
        for n in range(len(self.wedge)):
            lines = [d["points"][a:b] for a, b, o in zip(d["starts"], ends, d["owner"]) if o == n]
            paths = [place(p[:, :3]) for p in lines]
            r = np.clip(np.concatenate([p[:, 3] for p in lines]), 0.10, 0.9) * self.scale * 0.8
            v, f, _ = tube(paths, r, sides)
            mat = material(f"Neuron_{n:02d}", colors[n], roughness=0.5, glow=1.0)
            mesh(f"Neuron_{n:02d}", v, f, mat=mat)
            self.glow.append(mat.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"])
        glass = material("Glass", (0.55, 0.75, 1.0), roughness=0.25, alpha=0.045)
        for name, keep in (("Ellipsoid_Body", "eb"), ("Protocerebral_Bridge", "pb")):
            o = mesh(name, place(d[keep + "_v"]), d[keep + "_f"], mat=glass)
            slim = o.modifiers.new("Slim", "DECIMATE")
            slim.ratio = 0.05
        self.lines = [(place(d["points"][a:b, :3]), int(o)) for a, b, o in zip(d["starts"], ends, d["owner"])]
        self.colors = colors
        self.cam = camera(50)
        self.carriers = [{"lines": self.lines, "colors": colors, "kind": "lines", "object": "Compass_Centrelines"}]
        self.pose(0.6)

    def pose(self, t):
        heading = np.radians(-60 + 400 * ease(t, 0.05, 1.0))
        for w, s in zip(self.wedge, self.glow):
            s.default_value = 0.10 + 2.3 * np.exp(3.2 * (np.cos(w - heading) - 1))
        orbit(self.cam, 6.9 - 1.6 * ease(t), -30 + 56 * t, 12 - 14 * t, (0, 0, 0.20))
