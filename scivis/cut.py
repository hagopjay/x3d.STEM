"""Cut the STEM segment together: python cut.py <rendered frames> <live clips> <music.wav> <out.mp4>

Cycles pictures for the nine pieces, then the same pieces filmed live in X_ITE, then the end card. Words are set in Inter.
"""

import json
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FPS, W, H = 24, 854, 480
ORDER = ["compass", "capsid", "storm", "bridge", "links", "flow", "drum", "cloud", "cell"]
LIVE = ["storm", "cell", "bridge", "capsid"]
FONT = "/usr/share/fonts/opentype/inter/"


def font(size, weight="Regular"):
    return ImageFont.truetype(f"{FONT}Inter{'Display' if size > 24 else ''}-{weight}.otf", size)


def plate(draw_on):
    """Words on a transparent sheet with a soft dark edge behind them, as premultiplied colour and coverage."""
    words = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw_on(ImageDraw.Draw(words))
    a = np.asarray(words, np.float32) / 255
    return a[..., :3] * a[..., 3:], a[..., 3:]


def lay(picture, sheet, strength, shade=None):
    out = picture.astype(np.float32)
    if shade is not None:
        out *= 1 - shade * strength
    color, cover = sheet
    return np.clip(out * (1 - cover * strength) + color * 255 * strength, 0, 255).astype(np.uint8)


def fade(i, n, into=8, out=8):
    x = min(i / into if into else 1, (n - 1 - i) / out if out else 1, 1)
    return max(x, 0) ** 2 * (3 - 2 * max(x, 0))


def frames(folder, live):
    from page import lines

    said = lines()
    black = np.zeros((H, W, 3), np.uint8)
    shade = np.clip((np.linspace(0, 1, H)[:, None, None] - 0.62) / 0.38, 0, 1) ** 1.2 * 0.72

    def opening(d):
        d.text((W / 2, H / 2 - 24), "STEM", font=font(92, "SemiBold"), fill="white", anchor="mm")
        d.text((W / 2, H / 2 + 42), "real data, drawn in Blender, carried in X3D", font=font(21), fill=(214, 222, 235), anchor="mm")

    sheet = plate(opening)
    for i in range(FPS):
        yield lay(black, sheet, fade(i, FPS, 10, 5))
    for p in ORDER:
        with open(os.path.join(HERE, "cases", p + ".json"), encoding="utf-8") as f:
            title = json.load(f)["title"]

        def caption(d, title=title, line=said[p]):
            d.text((38, H - 74), title, font=font(31, "SemiBold"), fill="white", anchor="ls")
            d.text((39, H - 42), line, font=font(17), fill=(218, 226, 238), anchor="ls")

        sheet, names = plate(caption), sorted(n for n in os.listdir(os.path.join(folder, p)) if n[0].isdigit())
        for i, name in enumerate(names):
            with Image.open(os.path.join(folder, p, name)) as im:
                yield lay(np.asarray(im.convert("RGB")), sheet, fade(i, len(names), 10, 7), shade)

    clips = [subprocess.Popen(["ffmpeg", "-v", "error", "-i", os.path.join(live, p + ".mp4"), "-vf", f"scale={W // 2}:{H // 2}:flags=area", "-frames:v", str(6 * FPS), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE) for p in LIVE]

    def proof(d):
        d.rounded_rectangle((W / 2 - 236, H / 2 - 33, W / 2 + 236, H / 2 + 33), 33, fill=(8, 11, 18, 232))
        d.text((W / 2, H / 2), "The same data as X3D, live in a browser", font=font(24, "SemiBold"), fill="white", anchor="mm")

    sheet, w, h, n = plate(proof), W // 2, H // 2, 6 * FPS
    for i in range(n):
        wall = np.zeros((H, W, 3), np.uint8)
        for k, c in enumerate(clips):
            data = c.stdout.read(w * h * 3)
            if len(data) != w * h * 3:
                raise SystemExit(f"{LIVE[k]}: the live clip is shorter than {n} frames")
            wall[k // 2 * h : k // 2 * h + h, k % 2 * w : k % 2 * w + w] = np.frombuffer(data, np.uint8).reshape(h, w, 3)
        yield lay(wall, sheet, fade(i, n, 10, 8))
    for c in clips:
        c.stdout.close()
        c.wait()
    with open(os.path.join(HERE, "live", "crossing.json"), encoding="utf-8") as f:
        rows = json.load(f)
    worst, points = max(r["largest_error"] for r in rows), sum(r.get("points_checked", 0) for r in rows)
    voxels = sum(r.get("voxels_checked", 0) for r in rows)

    def ending(d):
        d.text((W / 2, 176), "Blender to X3D and back", font=font(44, "SemiBold"), fill="white", anchor="mm")
        d.text((W / 2, 228), f"{points:,} points, none off by more than {worst * 1e6:.1f} parts in a million", font=font(18), fill=(214, 222, 235), anchor="mm")
        d.text((W / 2, 256), f"{voxels:,} voxels, every one unchanged", font=font(18), fill=(214, 222, 235), anchor="mm")
        d.text((W / 2, 392), "Janelia hemibrain and OpenOrganelle, CC BY 4.0  ·  Protein Data Bank 1LP3  ·  NOAA NEXRAD  ·  Natural Earth  ·  Research Loom", font=font(13), fill=(150, 162, 182), anchor="mm")
        d.text((W / 2, 418), "github.com/hagopjay/x3d.STEM", font=font(15, "Medium"), fill=(255, 190, 120), anchor="mm")

    sheet, n = plate(ending), 4 * FPS
    for i in range(n):
        yield lay(black, sheet, fade(i, n, 10, 14))


def main(folder, live, music, out):
    to = subprocess.Popen(
        ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", music, "-c:v", "libx264", "-preset", "slow", "-crf", "17"]
        + ["-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", out],
        stdin=subprocess.PIPE,
    )
    n = 0
    for f in frames(folder, live):
        to.stdin.write(f.tobytes())
        n += 1
    to.stdin.close()
    if to.wait():
        raise SystemExit("ffmpeg failed")
    print(f"{out}: {n} frames, {n / FPS:g} s")


if __name__ == "__main__":
    main(*sys.argv[1:5])
