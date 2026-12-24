import bpy
import numpy as np
from mathutils import Matrix
from stage import camera, case, ease, material, mesh, orbit, ramp, sky, studio

RAMP = [(0.0, (0.07, 0.08, 0.36)), (0.3, (0.03, 0.36, 0.56)), (0.55, (0.16, 0.68, 0.62)), (0.75, (0.98, 0.72, 0.28)), (1.0, (0.92, 0.20, 0.16))]


class Piece:
    title, line = "The virus that carries gene therapy", "one protein, 60 copies: PDB 1LP3"
    scale = 1 / 146.0  # the shell's radius in angstrom becomes 1

    def build(self, sides=6):
        d, self.about = case("capsid")
        sky()
        studio(1.2)
        r = np.linalg.norm(d["verts"], axis=1)
        lo, hi = np.percentile(r, [1, 99.7])
        mat = material("Protein", roughness=0.42, coat=0.35, vertex=True)
        first = mesh("Copy_00", d["verts"] * self.scale, d["faces"], colors=ramp((r - lo) / (hi - lo), RAMP), mat=mat)
        self.copies, self.home, self.out = [first], [], []
        middle = d["verts"].mean(0)
        for i, (m, v) in enumerate(zip(d["turns"], d["shifts"])):
            if i:
                o = bpy.data.objects.new(f"Copy_{i:02d}", first.data)
                bpy.context.scene.collection.objects.link(o)
                self.copies.append(o)
            self.home.append(Matrix(np.block([[m, (v * self.scale)[:, None]], [np.zeros((1, 3)), 1]])))
            self.out.append((m @ middle) / np.linalg.norm(middle))
        self.order = np.argsort(np.argsort([o[2] + 0.35 * o[0] for o in self.out])) / 59
        glow = bpy.data.objects.new("Heart", bpy.data.lights.new("Heart", "POINT"))
        glow.data.energy, glow.data.color, glow.data.shadow_soft_size = 30, (1.0, 0.45, 0.15), 0.25
        glow["x3d_arsenal_skip"] = True
        bpy.context.scene.collection.objects.link(glow)
        self.cam = camera(50)
        whole = np.concatenate([d["verts"] @ m.T + v for m, v in zip(d["turns"], d["shifts"])]) * self.scale
        self.carriers = [{"object": [o.name for o in self.copies], "kind": "mesh", "truth": whole}]
        self.pose(1.0)

    def pose(self, t):
        for o, home, out, k in zip(self.copies, self.home, self.out, self.order):
            gap = 1.5 * (1 - ease(t, 0.02 + 0.30 * k, 0.32 + 0.30 * k))
            o.matrix_world = Matrix.Translation(np.array(out) * gap) @ home
        orbit(self.cam, 6.6 - 1.5 * ease(t, 0.1, 1.0), -35 + 70 * t, 16 - 6 * t)
