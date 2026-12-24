"""Hurricane Harvey making landfall, from the raw Level II scans of the Corpus Christi weather radar (KCRP).

Each scan is a set of cones. A grid column is read off the cones above it: ground range and height of the beam follow the
standard 4/3-earth model, and values between two cones are interpolated in height. No value is made up between scans.
"""

import datetime
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from common import fetch, save, witness
from scipy.ndimage import gaussian_filter, map_coordinates

BUCKET = "https://unidata-nexrad-level2.s3.amazonaws.com/"
HALF, STEP, FLOOR, RISE, LEVELS = 180.0, 2.5, 1.0, 0.75, 20  # km
RE = 6371.0 * 4 / 3
FIX = (28.1, -97.0)  # National Hurricane Center update, 04:00 UTC on 26 August 2017
FIX_TIME, LANDFALL = (datetime.datetime(2017, 8, 26, h, tzinfo=datetime.UTC) for h in (4, 3))  # landfall: about 10 PM CDT


def scan(url):
    from metpy.io import Level2File

    path, sha = fetch(url)
    f = Level2File(path)
    axis = np.arange(-HALF, HALF + STEP / 2, STEP)
    x, y = np.meshgrid(axis, axis, indexing="ij")
    ground, azimuth = np.hypot(x, y), np.degrees(np.arctan2(x, y)) % 360
    cones = {}
    for sweep in f.sweeps:
        gates = sweep[0][4].get(b"REF")
        if gates is None:
            continue
        head = gates[0]
        rows = [(r[0].az_angle, r[4][b"REF"][1]) for r in sweep if b"REF" in r[4]]
        rows.sort(key=lambda r: r[0])
        az = np.array([r[0] for r in rows])
        n = min(len(r[1]) for r in rows)
        data = np.array([r[1][:n] for r in rows], np.float32)
        data = np.where(np.isfinite(data), data, -10.0)
        e = np.radians(np.median([r[0].el_angle for r in sweep]))
        r = ground / np.cos(e)
        at = np.interp(azimuth, np.r_[az[-1] - 360, az, az[0] + 360], np.arange(-1, len(az) + 1))
        gate = (r - head.first_gate) / head.gate_width
        value = map_coordinates(np.vstack([data[-1:], data, data[:1]]), [at + 1, gate], order=1, cval=-10.0)
        value[gate < 0] = np.nan
        height = r * np.sin(e) + r**2 / (2 * RE)
        cones[round(float(np.degrees(e)), 1)] = (height, value)
    order = sorted(cones)
    heights = np.array([cones[k][0] for k in order])
    values = np.array([cones[k][1] for k in order])
    out = np.full((len(axis), len(axis), LEVELS), -10.0, np.float32)
    for k in range(LEVELS):
        z = FLOOR + k * RISE
        above = np.clip((heights < z).sum(0), 1, len(order) - 1)
        h0, h1 = np.take_along_axis(heights, above[None] - 1, 0)[0], np.take_along_axis(heights, above[None], 0)[0]
        v0, v1 = np.take_along_axis(values, above[None] - 1, 0)[0], np.take_along_axis(values, above[None], 0)[0]
        t = np.clip((z - h0) / np.maximum(h1 - h0, 1e-6), 0, 1)
        v = v0 + (v1 - v0) * t
        v[(z > heights[-1]) | ~np.isfinite(v)] = -10.0  # the cone of silence above the radar
        v[z < heights[0] - 1.0] = np.nan  # further below the lowest beam than a kilometre: not seen
        out[:, :, k] = v
    first = f.stid if isinstance(f.stid, str) else f.stid.decode()
    where = next(s[0][1] for s in f.sweeps)
    return f.dt, sha, np.round(np.clip(np.nan_to_num(out, nan=-10.0), -10, 70) + 10).astype(np.uint8), (where.lat, where.lon), first


def eye(volume, near=None):
    """Centre of the eye: where a quiet disc sits inside a ring of heavy rain, at 2.5 to 4 km height."""
    from scipy.signal import fftconvolve

    v = gaussian_filter(volume[:, :, 2:5].mean(2).astype(float), 1)
    n = int(45 / STEP)
    a = np.arange(-n, n + 1) * STEP
    r = np.hypot(*np.meshgrid(a, a, indexing="ij"))
    ring, disc = ((r > 18) & (r < 40)).astype(float), (r < 11).astype(float)
    s = fftconvolve(v, ring / ring.sum(), "same") - fftconvolve(v, disc / disc.sum(), "same")
    axis = np.arange(-HALF, HALF + STEP / 2, STEP)
    x, y = np.meshgrid(axis, axis, indexing="ij")
    s[(np.hypot(x, y) > 130) | (np.hypot(x, y) < 25)] = -99
    if near is not None:
        s[np.hypot(x - near[0], y - near[1]) > 22] = -99
    i = np.unravel_index(s.argmax(), s.shape)
    return np.array([axis[i[0]], axis[i[1]]]), float(s.max())


def main():
    with open(__file__.replace("storm.py", "storm-scans.txt"), encoding="utf-8") as f:
        urls = [BUCKET + line.strip() for line in f if line.strip()]
    with ProcessPoolExecutor(4) as pool:
        rows = list(pool.map(scan, urls))
    times = [r[0].replace(tzinfo=datetime.UTC) for r in rows]
    cube = np.array([r[2] for r in rows])
    lat, lon = rows[0][3]
    target = np.array([np.radians(FIX[1] - lon) * 6371 * np.cos(np.radians(FIX[0])), np.radians(FIX[0] - lat) * 6371])
    hit = min(range(len(times)), key=lambda i: abs((times[i] - LANDFALL).total_seconds()))
    check = min(range(len(times)), key=lambda i: abs((times[i] - FIX_TIME).total_seconds()))
    track = [None] * len(times)
    track[hit], strength = eye(cube[hit])
    for i in range(hit - 1, -1, -1):
        track[i] = eye(cube[i], track[i + 1])[0]
    for i in range(hit + 1, len(times)):
        track[i] = eye(cube[i], track[i - 1])[0]
    track = np.array(track)
    hours = np.array([(t - times[0]).total_seconds() / 3600 for t in times])
    speed = np.linalg.norm(track[hit] - track[0]) / max(hours[hit], 1e-6)
    save(
        "storm",
        {"low_plus_10": cube[:, :, :, :4].max(3), "landfall_volume_plus_10": cube[hit], "track_km": track.astype(np.float32), "unix": np.array([t.timestamp() for t in times])},
        {
            "title": "Hurricane Harvey comes ashore",
            "source": "NOAA NEXRAD Level II, radar KCRP (Corpus Christi, Texas), 25 to 26 August 2017",
            "url": BUCKET,
            "source_sha256": [r[1] for r in rows],
            "scans": [u.rsplit("/", 1)[1] for u in urls],
            "licence": "public domain (U.S. Government work)",
            "cite": "NOAA National Weather Service Radar Operations Center (1991), doi:10.7289/V5W9574V",
            "units": "reflectivity in dBZ (stored + 10), distances in km from the radar",
            "radar": [lat, lon],
            "grid": {"half_width_km": HALF, "step_km": STEP, "floor_km": FLOOR, "rise_km": RISE, "levels": LEVELS},
            "landfall_scan": hit,
            "fix": {"lat_lon": FIX, "time": FIX_TIME.isoformat(), "url": "https://www.nhc.noaa.gov/archive/2017/al09/al092017.update.08260358.shtml"},
            "times": [t.isoformat() for t in times],
            "low": "strongest echo between 1.0 and 3.25 km above the radar",
            "display": "Relief: the drawn height and the colour both stand for rain intensity, not for altitude. Between scans the relief is blended.",
        },
        [
            witness("eye_to_official_fix_km", np.linalg.norm(track[check] - target), "at most", 25, "eye found in the scan nearest 04:00 UTC against the National Hurricane Center position, given to a tenth of a degree"),
            witness("eye_contrast_dbz", strength, "at least", 10, "rain ring minus eye"),
            witness("eye_speed_kmh", speed, "at most", 25, "Harvey approached the coast slowly"),
            witness("peak_dbz", float(cube.max()) - 10, "at least", 50, "an eyewall reaches 50 dBZ"),
        ],
    )


if __name__ == "__main__":
    sys.exit(main())
