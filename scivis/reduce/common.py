"""Shared by the reducers: fetch public data with a recorded hash, and save a small case that carries its own origin."""

import hashlib
import json
import os
import urllib.request

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASES = os.path.join(ROOT, "cases")
CACHE = os.environ.get("SCIVIS_CACHE", os.path.expanduser("~/.cache/x3d-scivis"))


def fetch(url):
    """The file at a URL, downloaded once. Returns (path, sha256)."""
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, hashlib.sha256(url.encode()).hexdigest()[:12] + "-" + os.path.basename(url))
    if not os.path.exists(path):
        with urllib.request.urlopen(url, timeout=120) as r, open(path + ".part", "wb") as f:
            while block := r.read(1 << 20):
                f.write(block)
        os.replace(path + ".part", path)
    with open(path, "rb") as f:
        return path, hashlib.file_digest(f, "sha256").hexdigest()


def witness(name, observed, rule, limit, note):
    """One check of a case against something known independently of it. `rule` is 'at most', 'at least' or 'equals'."""
    observed = float(observed)
    ok = {"at most": observed <= limit, "at least": observed >= limit, "equals": observed == limit}[rule]
    return {"id": name, "observed": observed, "rule": rule, "limit": limit, "pass": bool(ok), "note": note}


def save(name, arrays, about, witnesses):
    """Write cases/<name>.npz and cases/<name>.json, unless a witness fails: a red case never replaces a green one."""
    red = [w for w in witnesses if not w["pass"]]
    if red or not witnesses:
        raise SystemExit(f"{name}: not saved, " + ("; ".join(f"{w['id']} = {w['observed']:g}" for w in red) or "no witness"))
    os.makedirs(CASES, exist_ok=True)
    path = os.path.join(CASES, name + ".npz")
    np.savez_compressed(path, **arrays)
    with open(path, "rb") as f:
        sha = hashlib.file_digest(f, "sha256").hexdigest()
    with open(os.path.join(CASES, name + ".json"), "w", encoding="utf-8") as f:
        json.dump({"case": name, **about, "witnesses": witnesses, "npz_sha256": sha}, f, indent=1, ensure_ascii=False)
        f.write("\n")
    print(f"{name}: {os.path.getsize(path) / 1e6:.2f} MB, {len(witnesses)} of {len(witnesses)} witnesses pass")
    for w in witnesses:
        print(f"   {w['id']}: {w['observed']:.6g} ({w['rule']} {w['limit']:g})")
