"""Put the bench on the site: python page.py <folder with one picture per piece>  writes docs/studies/scivis/v1/"""

import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "docs", "studies", "scivis", "v1")
ORDER = ["compass", "capsid", "storm", "bridge", "links", "flow", "drum", "cloud", "cell"]
FACTS = ("title", "source", "url", "licence", "cite", "units", "display")


def lines():
    """Each piece's one-line caption, read from its source so that this script does not need Blender."""
    import ast

    out = {}
    for p in ORDER:
        with open(os.path.join(HERE, "pieces", p + ".py"), encoding="utf-8") as f:
            for node in ast.walk(ast.parse(f.read())):
                if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Tuple) and [getattr(t, "id", "") for t in node.targets[0].elts][:2] == ["title", "line"]:
                    out[p] = ast.literal_eval(node.value)[1]
    return out


def main(pictures):
    os.makedirs(os.path.join(OUT, "live"), exist_ok=True)
    os.makedirs(os.path.join(OUT, "img"), exist_ok=True)
    with open(os.path.join(HERE, "live", "crossing.json"), encoding="utf-8") as f:
        crossed = {r["piece"]: r for r in json.load(f)}
    said, rows = lines(), []
    for p in ORDER:
        if not crossed[p]["pass"]:
            raise SystemExit(f"{p} did not pass its round trip; the page is not written")
        with open(os.path.join(HERE, "cases", p + ".json"), encoding="utf-8") as f:
            c = json.load(f)
        moves = os.path.exists(os.path.join(HERE, "live", p + "-play.x3d"))
        for name in [p + ".x3d"] + [p + "-play.x3d"] * moves:
            shutil.copyfile(os.path.join(HERE, "live", name), os.path.join(OUT, "live", name))
        shutil.copyfile(os.path.join(pictures, p + ".jpg"), os.path.join(OUT, "img", p + ".jpg"))
        rows.append({"id": p, "line": said[p], "moves": moves, **{k: c.get(k) for k in FACTS}, "witnesses": c["witnesses"], "crossing": crossed[p]})
    with open(os.path.join(HERE, "page.html"), encoding="utf-8") as f:
        html = f.read()
    data = json.dumps({"pieces": rows}, ensure_ascii=False).replace("</", "<\\/")
    with open(os.path.join(OUT, "index.html"), "w", encoding="utf-8") as f:
        f.write(html.replace("/*DATA*/null", data))
    size = sum(os.path.getsize(os.path.join(d, n)) for d, _, names in os.walk(OUT) for n in names)
    print(f"{os.path.relpath(OUT)}: {len(rows)} pieces, {size / 1e6:.1f} MB")


if __name__ == "__main__":
    main(sys.argv[1])
