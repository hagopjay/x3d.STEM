"""Look for new scientific work in Blender, drop what the atlas already knows, and rank the rest for a person or agent to read.

  python scout.py [--days 30] [--top 15]        writes inbox.json and prints it as a table

Three public indexes are asked: GitHub, Blender's extension directory and arXiv. Nothing found is downloaded or run. The
score only orders the reading. A source that cannot be reached is named in the inbox, so a quiet week and a broken week
never look the same.
"""

import argparse
import datetime
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
SCIENCE = (
    "scientific science simulation molecular protein microscopy neuron connectome medical mri dicom volume vtk netcdf climate weather ocean "
    "astronomy cosmology particle physics quantum chemistry crystal finite element cfd fluid geology terrain topology mathematics tensor "
    "visualization visualisation dataset"
).split()
CARRIES = "mesh geometry nodes curve instances point cloud isosurface streamline glyph x3d gltf usd vtk export".split()
OPEN = re.compile(r"\b(mit|apache|bsd|gpl|lgpl|mpl|cc0|cc-by|unlicense|isc)\b", re.I)
QUERIES = ["blender scientific visualization", "blender geometry nodes science", "blender simulation data", "blender microscopy", "blender molecular"]


def get(url):
    request = urllib.request.Request(url, headers={"User-Agent": "scivis-scout/1", "Accept": "application/json, application/atom+xml"})
    with urllib.request.urlopen(request, timeout=40) as r:
        return r.read().decode("utf-8")


def github(since):
    found = {}
    for q in QUERIES:
        ask = urllib.parse.urlencode({"q": f"{q} pushed:>={since}", "sort": "stars", "per_page": 30})
        for r in json.loads(get("https://api.github.com/search/repositories?" + ask))["items"]:
            found[r["html_url"]] = {
                "name": r["full_name"],
                "url": r["html_url"],
                "text": r["description"] or "",
                "licence": (r.get("license") or {}).get("spdx_id") or "none stated",
                "date": r["pushed_at"][:10],
                "stars": r["stargazers_count"],
                "source": "github",
            }
        time.sleep(7)  # ten searches a minute without a token
    return list(found.values())


def extensions(since):
    rows = json.loads(get("https://extensions.blender.org/api/v1/extensions/"))["data"]
    return [
        {
            "name": f"{r['name']} {r['version']}",
            "url": r.get("website") or f"https://extensions.blender.org/add-ons/{r['id'].replace('_', '-')}/",
            "text": " ".join([r.get("tagline") or "", *(r.get("tags") or [])]),
            "licence": ", ".join(r.get("license") or []) or "none stated",
            "date": "",
            "stars": 0,
            "source": "blender extensions",
        }
        for r in rows
    ]


def arxiv(since):
    ask = urllib.parse.urlencode({"search_query": 'abs:"Blender" AND (abs:visualization OR abs:rendering) AND abs:scientific', "sortBy": "submittedDate", "sortOrder": "descending", "max_results": 40})
    a = {"a": "http://www.w3.org/2005/Atom"}
    rows = []
    for e in ET.fromstring(get("https://export.arxiv.org/api/query?" + ask)).findall("a:entry", a):
        text = lambda tag: " ".join((e.findtext("a:" + tag, "", a)).split())  # noqa: B023, E731
        if text("published")[:10] >= since:
            rows.append({"name": text("title"), "url": re.sub(r"v\d+$", "", text("id")).replace("http://", "https://"), "text": text("summary"), "licence": "paper", "date": text("published")[:10], "stars": 0, "source": "arxiv"})
    return rows


SOURCES = {"github": github, "blender extensions": extensions, "arxiv": arxiv}


def key(url):
    """One spelling for a page, so www, a trailing slash or a letter's case does not make a second find of it."""
    p = urllib.parse.urlsplit(url.lower())
    return p.netloc.removeprefix("www.") + p.path.rstrip("/").removesuffix(".git")


def words(text, wanted):
    have = set(re.findall(r"[a-z0-9]+", text.lower()))
    return sorted(w for w in wanted if w in have)


def score(row, today):
    """0 to 10: is it science, could X3D carry it, may we build on it, is it alive. Returns None if it is not science."""
    text = row["name"] + " " + row["text"]
    science = words(text, SCIENCE)
    if not science:
        return None
    carries = words(text, CARRIES)
    fresh = 1.0
    if row["date"]:
        fresh = max(0.0, 1 - (today - datetime.date.fromisoformat(row["date"])).days / 365)
    row["why"] = {"science": science, "carries": carries, "open_licence": bool(OPEN.search(row["licence"]))}
    return round(min(len(science), 4) + min(len(carries), 3) * 0.8 + 1.5 * row["why"]["open_licence"] + fresh + min(row["stars"], 1000) / 1000 * 1.1, 2)


def rank(rows, known, today):
    out = {}
    for r in rows:
        value = score(r, today)
        if value is not None and key(r["url"]) not in known:
            out.setdefault(key(r["url"]), r | {"score": value})
    return sorted(out.values(), key=lambda r: (-r["score"], r["url"]))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--days", type=int, default=30)
    p.add_argument("--top", type=int, default=15)
    p.add_argument("--out", default=os.path.join(HERE, "inbox.json"))
    a = p.parse_args(argv)
    today = datetime.datetime.now(datetime.timezone.utc).date()
    since = (today - datetime.timedelta(days=a.days)).isoformat()
    with open(os.path.join(HERE, "atlas.json"), encoding="utf-8") as f:
        known = {key(u) for e in json.load(f)["entries"] for u in [e["url"], *e["also"]]}
    rows, health = [], {}
    for name, ask in SOURCES.items():
        try:
            got = ask(since)
            health[name] = f"{len(got)} read"
            rows += got
        except (OSError, KeyError, ValueError, ET.ParseError) as e:
            health[name] = f"not reached: {type(e).__name__}: {str(e)[:120]}"
    best = rank(rows, known, today)[: a.top]
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump({"day": today.isoformat(), "since": since, "sources": health, "finds": best}, f, indent=1, ensure_ascii=False)
        f.write("\n")
    for name, state in health.items():
        print(f"{name}: {state}")
    for r in best:
        print(f"{r['score']:5.2f}  {r['name'][:60]:60}  {r['licence'][:18]:18}  {r['url']}")
    return 1 if all(s.startswith("not reached") for s in health.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
