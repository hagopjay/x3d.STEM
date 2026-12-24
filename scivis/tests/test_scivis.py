"""python -m unittest discover -s scivis/tests      The Blender tests need bpy and X3D_BLENDER_IO, and say so if skipped."""

import datetime
import hashlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for folder in (HERE, os.path.join(HERE, "reduce")):
    sys.path.insert(0, folder)
import mcp as bench  # noqa: E402
import scout  # noqa: E402

PIECES = bench.PIECES
BLENDER = importlib.util.find_spec("bpy") and os.path.isdir(os.path.expanduser(os.environ.get("X3D_BLENDER_IO", "~/x3d-blender-io")))


def read(*path):
    with open(os.path.join(HERE, *path), encoding="utf-8") as f:
        return json.load(f)


class Cases(unittest.TestCase):
    def test_every_case_is_bound_to_its_numbers_and_green(self):
        for p in PIECES:
            c = read("cases", p + ".json")
            with open(os.path.join(HERE, "cases", p + ".npz"), "rb") as f:
                self.assertEqual(hashlib.file_digest(f, "sha256").hexdigest(), c["npz_sha256"], p)
            self.assertGreaterEqual(len(c["witnesses"]), 2, p)
            for w in c["witnesses"]:
                right = {"at most": w["observed"] <= w["limit"], "at least": w["observed"] >= w["limit"], "equals": w["observed"] == w["limit"]}[w["rule"]]
                self.assertTrue(right and w["pass"], (p, w["id"]))
            for key in ("source", "licence", "cite", "units", "display"):
                self.assertTrue(c.get(key), (p, key))

    def test_a_red_witness_is_never_saved(self):
        from common import save, witness

        with tempfile.TemporaryDirectory() as folder, mock.patch("common.CASES", folder):
            with self.assertRaises(SystemExit):
                save("x", {}, {}, [witness("w", 2, "at most", 1, "")])
            with self.assertRaises(SystemExit):
                save("x", {}, {}, [])
            self.assertEqual(os.listdir(folder), [])

    def test_every_piece_crossed(self):
        rows = {r["piece"]: r for r in read("live", "crossing.json")}
        self.assertEqual(set(rows), set(PIECES))
        for r in rows.values():
            self.assertTrue(r["pass"] and (r.get("moved_point_caught") or r.get("changed_voxel_caught")), r["piece"])


class Scout(unittest.TestCase):
    TODAY = datetime.date(2026, 12, 24)

    def row(self, **k):
        return {"name": "a", "url": "https://github.com/a/a", "text": "protein mesh in blender", "licence": "MIT", "date": "2026-12-20", "stars": 0, "source": "github", **k}

    def test_known_finds_are_dropped_however_they_are_spelled(self):
        known = {scout.key("https://www.github.com/A/a/")}
        self.assertEqual(scout.rank([self.row(), self.row(url="https://github.com/a/A.git")], known, self.TODAY), [])
        self.assertEqual(len(scout.rank([self.row(), self.row(url="https://github.com/a/a/")], set(), self.TODAY)), 1)

    def test_order_is_science_first(self):
        best = scout.rank([self.row(url="u1", text="protein mesh"), self.row(url="u2", text="protein simulation mesh instances x3d"), self.row(url="u3", text="cute donut")], set(), self.TODAY)
        self.assertEqual([r["url"] for r in best], ["u2", "u1"])

    def test_popularity_alone_does_not_win(self):
        a, b = self.row(text="simulation", stars=900000, licence="none stated"), self.row(text="simulation volume isosurface netcdf")
        self.assertGreater(scout.score(b, self.TODAY), scout.score(a, self.TODAY))

    def test_a_source_that_fails_is_named(self):
        def broken(since):
            raise OSError("no route")

        with tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()):
            out = os.path.join(folder, "inbox.json")
            with mock.patch.dict(scout.SOURCES, {"github": broken, "arxiv": lambda s: [], "blender extensions": lambda s: [self.row(url="https://x.org/new")]}):
                self.assertEqual(scout.main(["--out", out]), 0)
            with open(out, encoding="utf-8") as f:
                got = json.load(f)
            self.assertIn("not reached", got["sources"]["github"])
            self.assertEqual(len(got["finds"]), 1)
            with mock.patch.dict(scout.SOURCES, dict.fromkeys(scout.SOURCES, broken)):
                self.assertEqual(scout.main(["--out", out]), 1)

    def test_answers_are_read(self):
        atom = """<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>http://arxiv.org/abs/2612.00001v2</id><published>2026-12-10T00:00:00Z</published>
        <title>Blender
        volumes</title><summary>A simulation.</summary></entry></feed>"""
        with mock.patch.object(scout, "get", lambda url: atom):
            rows = scout.arxiv("2026-12-01")
            self.assertEqual((rows[0]["url"], rows[0]["name"]), ("https://arxiv.org/abs/2612.00001", "Blender volumes"))
            self.assertEqual(scout.arxiv("2026-12-20"), [])
        items = {"items": [{"html_url": "https://github.com/a/b", "full_name": "a/b", "description": None, "license": None, "pushed_at": "2026-12-01T00:00:00Z", "stargazers_count": 3}]}
        with mock.patch.object(scout, "get", lambda url: json.dumps(items)), mock.patch.object(scout.time, "sleep"):
            self.assertEqual(scout.github("2026-11-01")[0]["licence"], "none stated")


class Atlas(unittest.TestCase):
    def test_entries_are_whole_and_unique(self):
        rows = read("atlas.json")["entries"]
        self.assertEqual(len({r["id"] for r in rows}), len(rows))
        self.assertEqual(len({scout.key(r["url"]) for r in rows}), len(rows))
        for r in rows:
            self.assertIn(r["status"], ("next", "watch", "rebuilt", "adopted", "closed"), r["id"])
            for key in ("licence", "technique", "x3d_route", "note", "seen"):
                self.assertTrue(r[key], (r["id"], key))


class Bench(unittest.TestCase):
    def ask(self, *messages):
        text = "".join(json.dumps(m) + "\n" for m in messages)
        done = subprocess.run([sys.executable, os.path.join(HERE, "mcp.py")], input=text, capture_output=True, text=True, timeout=60)
        return [json.loads(line) for line in done.stdout.splitlines()]

    def tool(self, name, **arguments):
        return {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}}

    def test_it_speaks_the_protocol(self):
        start, tools, unknown = self.ask(
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "nope"},
        )
        self.assertEqual(start["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual(len(tools["result"]["tools"]), 7)
        self.assertEqual(unknown["error"]["code"], -32601)

    def test_it_refuses_what_it_should(self):
        for wrong in (
            self.tool("run_python", code="1"),
            self.tool("cross", piece="../../x"),
            self.tool("port", source="../../etc/passwd", target="x.x3d"),
            self.tool("port", source="atlas.json", target="atlas.json"),
            self.tool("still", piece="drum", moment=True, out="a.png"),
            self.tool("still", piece="drum", moment=0.5, out="README.md"),
        ):
            self.assertTrue(self.ask(wrong)[0]["result"]["isError"], wrong)

    def test_it_answers_from_the_atlas(self):
        got = json.loads(self.ask(self.tool("atlas", words="microscopy"))[0]["result"]["content"][0]["text"])
        self.assertIn("microscopy-nodes", [e["id"] for e in got])


@unittest.skipUnless(BLENDER, "needs bpy and X3D_BLENDER_IO")
class Port(unittest.TestCase):
    def test_what_nodes_make_arrives(self):
        import port

        with tempfile.TemporaryDirectory() as folder:
            at = lambda n: os.path.join(folder, n)  # noqa: E731
            port.specimen(at("a.blend"))
            there = port.port(at("a.blend"), at("a.x3d"))
            back = port.port(at("a.x3d"), at("b.blend"))
            glb = port.port(at("a.x3d"), at("b.glb"), iso=0.5)
            with self.assertRaises(SystemExit):
                port.port(at("a.x3d"), at("c.glb"))
            self.assertEqual((there["shapes"], there["copies"], there["points"], there["lines"], there["volumes"], there["voxels"], glb["volumes_as_isosurface"]), (3, 27, 200, 1, ["Fog"], 32768, ["Fog"]))
            for r in (there, back, glb):
                self.assertTrue(r["pass"], r)
            with open(at("a.x3d"), encoding="utf-8") as f:
                self.assertEqual(f.read().count("USE=\"ME_"), 24)  # 25 copies of one ball, stored once

    def test_a_changed_voxel_and_a_moved_box_are_noticed(self):
        import numpy as np
        import port

        values, at = np.random.default_rng(1).random((4, 5, 6)), np.vstack([np.zeros(3), np.eye(3)])
        other = values.copy()
        other[1, 2, 3] += 1e-9
        self.assertEqual(port.same({"a": (values, at)}, {"b": (values.copy(), at)}), (0, 0.0))
        self.assertEqual(port.same({"a": (values, at)}, {"a": (other, at)})[0], 1)
        self.assertGreater(port.same({"a": (values, at)}, {"a": (values, at + 0.001)})[1], port.LIMIT)
        self.assertEqual(port.same({"a": (values, at)}, {})[0], values.size)

    def test_a_missing_point_is_noticed(self):
        import numpy as np
        import port

        a = np.random.default_rng(1).random((500, 3))
        self.assertGreater(port.apart(a, a[1:]), port.LIMIT)
        self.assertEqual(port.apart(a, a[::-1]), 0)


if __name__ == "__main__":
    unittest.main()
