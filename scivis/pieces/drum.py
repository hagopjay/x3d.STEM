import numpy as np
from stage import camera, case, ease, material, mesh, orbit, paint, ramp, sky, studio, tube

SWING = [(0.0, (0.05, 0.62, 0.95)), (0.35, (0.10, 0.25, 0.50)), (0.5, (0.09, 0.10, 0.17)), (0.65, (0.55, 0.14, 0.22)), (1.0, (0.99, 0.42, 0.22))]


class Piece:
    title, line = "Two notes on one drum", "Resonance Loom: the exact wave, held to 1 part in 10\u00b9\u2075"
    scale, stretch = 2.5, 9.0

    def place(self, u):
        lx, lz = self.about["sides"]
        return np.stack([(self.x - lx / 2) * self.scale, -(self.z - lz / 2) * self.scale, u * self.scale * self.stretch], -1).reshape(-1, 3)

    def build(self, sides=6):
        d, self.about = case("drum")
        self.x, self.z, self.u = d["x"].astype(float), d["z"].astype(float), d["u"].astype(float)
        sky()
        studio(1.7)
        n, m = self.x.shape
        i, j = np.meshgrid(np.arange(n - 1), np.arange(m - 1), indexing="ij")
        a = (i * m + j).ravel()
        self.faces = np.stack([a, a + 1, a + m + 1, a + m], 1)
        self.o = mesh("Membrane", self.place(self.u[0]), self.faces, colors=np.zeros((n * m, 3)), mat=material("Skin", roughness=0.28, coat=0.5, vertex=True))
        lx, lz = (s * self.scale / 2 for s in self.about["sides"])
        rim = np.array([[-lx, -lz, 0], [lx, -lz, 0], [lx, lz, 0], [-lx, lz, 0]])
        rim = np.concatenate([np.linspace(rim[k], rim[(k + 1) % 4], 24, endpoint=False) for k in range(4)])
        v, f, _ = tube([rim], 0.028, 10, closed=True)
        mesh("Rim", v, f, mat=material("Brass", (0.95, 0.72, 0.38), metallic=1.0, roughness=0.25))
        self.grid = [np.arange(m) + m * k for k in range(0, n, 8)] + [np.arange(n) * m + k for k in range(0, m, 8)]
        pts = [self.place(self.u[0])[g] for g in self.grid]
        v, f, self.wire_owner = tube(pts, 0.0035, 4)
        self.wire = mesh("Wires", v, f, mat=material("Chalk", (0.85, 0.92, 1.0), glow=0.35))
        self.offset = v - np.concatenate(pts)[self.wire_owner]
        self.cam = camera(50)
        self.carriers = [{"object": "Membrane", "kind": "mesh", "truth": self.place(self.u[0])}]
        self.moment(0)
        self.pose(0.0)

    def moment(self, k):
        """Show one computed moment."""
        p, u = self.place(self.u[k]), self.u[k]
        self.o.data.vertices.foreach_set("co", p.astype(np.float32).ravel())
        paint(self.o.data, ramp(np.clip(u.ravel() / 0.030, -1, 1) / 2 + 0.5, SWING))
        self.o.data.update()
        w = np.concatenate([p[g] for g in self.grid])[self.wire_owner] + self.offset
        self.wire.data.vertices.foreach_set("co", w.astype(np.float32).ravel())
        self.wire.data.update()
        self.carriers[0]["truth"] = p

    def pose(self, t):
        self.moment(int(t * len(self.u)) % len(self.u))
        orbit(self.cam, 5.7 - 0.9 * ease(t), -30 + 45 * t, 27 - 8 * t, (0, 0, -0.05))
