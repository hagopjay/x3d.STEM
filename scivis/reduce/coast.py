"""The Texas coast around the Corpus Christi radar, from Natural Earth (public domain), in km from the radar."""

import json
import os

import numpy as np
from common import CASES, fetch

URL = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_10m_coastline.geojson"

if __name__ == "__main__":
    path, _ = fetch(URL)
    with open(os.path.join(CASES, "storm.json"), encoding="utf-8") as f:
        lat, lon = json.load(f)["radar"]
    lines = []
    with open(path, encoding="utf-8") as f:
        for feature in json.load(f)["features"]:
            g = feature["geometry"]
            for part in [g["coordinates"]] if g["type"] == "LineString" else g["coordinates"]:
                p = np.array(part)[:, :2]
                km = np.radians(p - [lon, lat]) * 6371 * [np.cos(np.radians(lat)), 1]
                inside = np.abs(km).max(1) < 190
                for run in np.split(np.arange(len(p)), np.flatnonzero(np.diff(inside.astype(int))) + 1):
                    if inside[run[0]] and len(run) > 1:
                        lines.append(np.round(km[run], 2))
    np.savez_compressed(os.path.join(CASES, "coast.npz"), points=np.concatenate(lines).astype(np.float32), starts=np.cumsum([0] + [len(x) for x in lines])[:-1])
    print(len(lines), "lines,", sum(map(len, lines)), "points")
