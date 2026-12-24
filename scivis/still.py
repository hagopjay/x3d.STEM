"""One picture of one piece: python still.py <piece> <moment 0..1> <out.png> [samples] [width]"""

import os
import sys
import time

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pieces  # noqa: E402
import stage  # noqa: E402


def cycles(scene, samples=12, size=(854, 480)):
    scene.render.engine = "CYCLES"
    c, r = scene.cycles, scene.render
    c.samples, c.use_adaptive_sampling, c.use_denoising, c.denoiser = samples, False, True, "OPENIMAGEDENOISE"
    c.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    c.max_bounces, c.diffuse_bounces, c.glossy_bounces, c.transmission_bounces, c.transparent_max_bounces = 3, 1, 2, 2, 10
    c.caustics_reflective = c.caustics_refractive = False
    c.sample_clamp_indirect = 4.0
    r.resolution_x, r.resolution_y, r.resolution_percentage = *size, 100
    r.use_persistent_data = True
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = 0.35


if __name__ == "__main__":
    name, at, out = sys.argv[1], float(sys.argv[2]), os.path.abspath(sys.argv[3])
    samples, width = (int(a) for a in (sys.argv[4:] + ["12", "854"][len(sys.argv) - 4 :])[:2])
    scene = stage.clear()
    piece = pieces.load(name)()
    kw = {"steps": [int(59 * at)]} if name == "bridge" else {}
    piece.build(**kw)
    piece.pose(at)
    cycles(scene, samples, (width, round(width * 9 / 16)))
    if hasattr(piece, "tune"):
        piece.tune(scene.cycles)
    scene.render.filepath = out
    was = time.time()
    bpy.ops.render.render(write_still=True)
    print(f"{name}: {time.time() - was:.1f} s")
