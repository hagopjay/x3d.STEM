"""The SciVis bench for any MCP client: python mcp.py  (JSON-RPC over stdin and stdout, standard library only)

Seven named tools with checked arguments, and deliberately none that runs code it is sent. Blender work happens in a child
process, so a crash there costs one answer and not the server. Files are read and written only inside SCIVIS_FOLDER
(default: this folder), and an existing file is never overwritten.
"""

import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FOLDER = os.path.realpath(os.environ.get("SCIVIS_FOLDER", HERE))
VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
PIECES = ["capsid", "compass", "storm", "bridge", "links", "flow", "drum", "cloud", "cell"]


def tool(name, text, read_only=False, **properties):
    needed = [k for k, v in properties.items() if v.pop("needed", False)]
    return {
        "name": name,
        "description": text,
        "inputSchema": {"type": "object", "properties": properties, "required": needed, "additionalProperties": False},
        "annotations": {"readOnlyHint": read_only, "destructiveHint": False},
    }


PIECE = {"type": "string", "enum": PIECES}
TOOLS = [
    tool("atlas", "Search what is known about scientific visualisation in Blender: finds, licences, techniques, routes to X3D.", True, words={"type": "string"}),
    tool("scout", "Ask GitHub, Blender's extension directory and arXiv for new work and rank it. Downloads nothing.", False, days={"type": "integer"}),
    tool("pieces", "The pieces in this repository with their data source, licence, witnesses and round-trip result.", True),
    tool("reduce", "Rebuild one piece's case from its public data. It is saved only if every witness passes.", False, piece=dict(PIECE, needed=True)),
    tool("still", "Render one picture of a piece in Cycles.", False, piece=dict(PIECE, needed=True), moment={"type": "number", "needed": True}, out={"type": "string", "needed": True}),
    tool("cross", "Take a piece from Blender to X3D and back and measure the result against its case.", False, piece=dict(PIECE, needed=True)),
    tool(
        "port",
        "Carry any .blend, .glb, .ply, .usd, VTK or .x3d file to .x3d, .blend or .glb, and measure what arrived.",
        False,
        source={"type": "string", "needed": True},
        target={"type": "string", "needed": True},
        iso={"type": "number", "description": "turn volumes into their isosurface at this value instead of carrying them"},
    ),
]
KINDS = {"string": str, "integer": int, "number": (int, float)}


def inside(path):
    full = os.path.realpath(os.path.join(FOLDER, path))
    if os.path.commonpath([full, FOLDER]) != FOLDER:
        raise RuntimeError(f"{path} is outside {FOLDER}")
    return full


def fresh(path):
    full = inside(path)
    if os.path.exists(full):
        raise RuntimeError(f"{path} exists already; choose another name")
    return full


def run(script, *arguments):
    done = subprocess.run([sys.executable, os.path.join(HERE, script), *map(str, arguments)], capture_output=True, text=True, timeout=1800, stdin=subprocess.DEVNULL)
    text = (done.stdout + ("\n" + done.stderr if done.returncode else "")).strip()
    return {"exit": done.returncode, "output": text[-6000:]}


def read(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as f:
        return json.load(f)


def call(name, a):
    if name == "atlas":
        wanted = a.get("words", "").lower().split()
        return [e for e in read("atlas.json")["entries"] if all(w in json.dumps(e).lower() for w in wanted)]
    if name == "scout":
        return run("scout.py", "--days", a.get("days", 30))
    if name == "pieces":
        crossed = {r["piece"]: r for r in read("live/crossing.json")}
        rows = []
        for p in PIECES:
            c = read(f"cases/{p}.json")
            rows.append({k: c.get(k) for k in ("case", "title", "source", "licence", "cite", "witnesses")} | {"crossing": crossed.get(p)})
        return rows
    if name == "reduce":
        script = {"flow": "loom.py", "drum": "loom.py", "cloud": "loom.py"}.get(a["piece"], a["piece"] + ".py")
        return run(os.path.join("reduce", script))
    if name == "still":
        return run("still.py", a["piece"], min(max(a["moment"], 0), 1), fresh(a["out"]))
    if name == "cross":
        return run("cross.py", a["piece"])
    return run("port.py", inside(a["source"]), fresh(a["target"]), *(["--iso", a["iso"]] if "iso" in a else []))


def check(name, a):
    schema = next((t["inputSchema"] for t in TOOLS if t["name"] == name), None)
    if schema is None:
        raise RuntimeError(f"no tool {name!r}")
    if not isinstance(a, dict):
        raise RuntimeError("arguments must be an object")
    known = schema["properties"]
    wrong = [f"{k} is missing" for k in schema["required"] if k not in a]
    for k, v in a.items():
        if k not in known:
            wrong.append(f"{k} is not an argument")
        elif isinstance(v, bool) or not isinstance(v, KINDS[known[k]["type"]]):
            wrong.append(f"{k} must be a {known[k]['type']}")
        elif "enum" in known[k] and v not in known[k]["enum"]:
            wrong.append(f"{k} must be one of {', '.join(known[k]['enum'])}")
    if wrong:
        raise RuntimeError(f"{name}: " + "; ".join(wrong))


def answer(message):
    method, params = message.get("method"), message.get("params") or {}
    if method == "initialize":
        asked = params.get("protocolVersion")
        return {"protocolVersion": asked if asked in VERSIONS else VERSIONS[0], "capabilities": {"tools": {}}, "serverInfo": {"name": "x3d-scivis", "version": "1.0.0"}}
    if method == "tools/list":
        return {"tools": TOOLS}
    if method == "ping":
        return {}
    if method == "tools/call":
        try:
            check(params.get("name"), params.get("arguments") or {})
            result, bad = call(params["name"], params.get("arguments") or {}), False
            bad = isinstance(result, dict) and result.get("exit", 0) != 0
        except (RuntimeError, OSError, subprocess.TimeoutExpired) as e:
            result, bad = str(e), True
        return {"content": [{"type": "text", "text": result if isinstance(result, str) else json.dumps(result, ensure_ascii=False)}], "isError": bad}
    raise LookupError(method)


def main():
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            message = json.loads(line)
        except ValueError:
            print(json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "not JSON"}}), flush=True)
            continue
        if not isinstance(message, dict) or "id" not in message:
            continue
        reply = {"jsonrpc": "2.0", "id": message["id"]}
        try:
            reply["result"] = answer(message)
        except LookupError:
            reply["error"] = {"code": -32601, "message": f"no method {message.get('method')!r}"}
        print(json.dumps(reply, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
