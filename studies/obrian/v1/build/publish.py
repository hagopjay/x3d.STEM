#!/usr/bin/env python3 -I
"""Copy the runnable files of this study into a hosting folder (default docs/studies/obrian/v1 of this repo; x3d.demo uses docs/demos/obrian-enso/v1).
Usage: publish.py DEST     Copies index.html, serve.py, README.md, DATA-ATTRIBUTION.md, vendor/, scenes/, receipts/, blender/*.jpg+shots.json, data/page-data.json + manifest.json.
Afterwards compare `find DEST` with `git ls-files DEST`: a stray .gitignore can silently skip a copied folder."""
import os, shutil, sys
here = os.path.dirname(os.path.abspath(__file__)); src = os.path.normpath(os.path.join(here, ".."))
dest = sys.argv[1] if len(sys.argv) > 1 else os.path.normpath(os.path.join(src, "..", "..", "..", "docs", "studies", "obrian", "v1"))
os.makedirs(dest, exist_ok=True)
for f in ("index.html", "serve.py", "README.md", "DATA-ATTRIBUTION.md"): shutil.copy2(os.path.join(src, f), dest)
for d in ("vendor", "scenes", "receipts"): shutil.copytree(os.path.join(src, d), os.path.join(dest, d), dirs_exist_ok=True)
os.makedirs(os.path.join(dest, "data"), exist_ok=True)
for f in ("page-data.json", "manifest.json"): shutil.copy2(os.path.join(src, "data", f), os.path.join(dest, "data", f))
b = os.path.join(src, "blender"); os.makedirs(os.path.join(dest, "blender"), exist_ok=True)
for f in os.listdir(b):
    if f.endswith((".jpg", ".json")): shutil.copy2(os.path.join(b, f), os.path.join(dest, "blender", f))
print("published to", dest)
