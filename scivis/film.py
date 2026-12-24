"""The STEM segment of the reel: every piece for a few seconds, rendered in Cycles, resumable at any frame.

  python film.py render <folder> [piece ...]    writes <folder>/<piece>/0000.png and so on, and skips what is there
"""

import os
import sys
import time

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pieces  # noqa: E402
import stage  # noqa: E402
from still import cycles  # noqa: E402

FPS = 24
SECONDS = {"compass": 5}  # the opening shot; the others get four
ORDER = ["compass", "capsid", "storm", "bridge", "links", "flow", "drum", "cloud", "cell"]


def render(folder, names, samples=8, step=1):
    for name in names:
        out = os.path.join(folder, name)
        os.makedirs(out, exist_ok=True)
        frames = FPS * SECONDS.get(name, 4)
        todo = [i for i in range(0, frames, step) if not os.path.exists(os.path.join(out, f"{i:04d}.png"))]
        if not todo:
            continue
        scene = stage.clear()
        piece = pieces.load(name)()
        piece.build()
        cycles(scene, samples)
        if hasattr(piece, "tune"):
            piece.tune(scene.cycles)
        was = time.time()
        for i in todo:
            piece.pose(i / (frames - 1))
            part = os.path.join(out, f"part-{i:04d}.png")
            scene.render.filepath = part
            scene.cycles.seed = i
            bpy.ops.render.render(write_still=True)
            os.replace(part, os.path.join(out, f"{i:04d}.png"))
        print(f"{name}: {len(todo)} frames, {(time.time() - was) / len(todo):.2f} s each", flush=True)


if __name__ == "__main__":
    render(sys.argv[2], sys.argv[3:] or ORDER)
