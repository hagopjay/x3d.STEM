#!/usr/bin/env python3 -I
"""Run x3d_mcp's schema and semantic validators over every scene; write receipts/validate.json.
X3D_MCP_SRC=/path/to/x3d_mcp/src (default /home/user/x3d_mcp/src); needs lxml and jsonschema."""
import glob, hashlib, json, os, subprocess, sys, datetime
src = os.environ.get("X3D_MCP_SRC", "/home/user/x3d_mcp/src"); sys.path.insert(0, src)
from validation.validate import validate_xml
from validation.semantic import semantic_diagnostics
here = os.path.dirname(os.path.abspath(__file__)); sc = os.path.join(here, "..", "scenes"); out = {}
for p in sorted(glob.glob(os.path.join(sc, "*.x3d"))):
    t = open(p).read(); r = validate_xml(t); d = semantic_diagnostics(t)
    sev = {}; chk = {}
    for x in d: sev[x.level] = sev.get(x.level, 0) + 1; chk[x.check] = chk.get(x.check, 0) + 1
    import re
    kinds = {}
    for e in r.get("errors", []):
        k = re.sub(r"^Line \d+: ", "", e)[:150]; kinds[k] = kinds.get(k, 0) + 1
    out[os.path.basename(p)] = {"sha256": hashlib.sha256(t.encode()).hexdigest(), "schema_valid": bool(r.get("valid")), "schema_version": r.get("schema_version"), "schema_error_count": len(r.get("errors", [])), "schema_error_kinds": kinds,
                                "semantic_count": len(d), "semantic_by_level": sev, "semantic_by_check": chk, "semantic_first": [x.message[:160] for x in d if x.level != "info"][:5]}
    print(os.path.basename(p), out[os.path.basename(p)]["schema_valid"], len(r.get("errors", [])), sev)
sha = subprocess.run(["git", "-C", os.path.dirname(src), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
os.makedirs(os.path.join(here, "..", "receipts"), exist_ok=True)
json.dump({"validator": "x3d_mcp validation.validate.validate_xml + validation.semantic.semantic_diagnostics", "x3d_mcp_commit": sha, "python": sys.version.split()[0],
           "run": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "scenes": out}, open(os.path.join(here, "..", "receipts", "validate.json"), "w"), indent=1)
