"""The moving pieces as X3D that plays by itself: python play.py [piece ...]  writes live/<piece>-play.x3d

The clock is a TimeSensor and the motion is standard X3D, with no script. A field over time is one ElevationGrid for each
computed or measured moment, with its colours as a small picture inside the file, chosen by an IntegerSequencer. Nothing is
blended here, so what stands on the screen is always a moment that exists in the case.
"""

import base64
import io
import os
import sys

import bpy
import numpy as np
from lxml import etree
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pieces  # noqa: E402
import stage  # noqa: E402

LIVE = os.path.join(HERE, "live")
HEAD = """<?xml version='1.0' encoding='UTF-8'?>
<!DOCTYPE X3D PUBLIC "ISO//Web3D//DTD X3D 4.0//EN" "https://www.web3d.org/specifications/x3d-4.0.dtd">
<X3D xmlns:xsd="http://www.w3.org/2001/XMLSchema-instance" version="4.0" profile="Immersive" xsd:noNamespaceSchemaLocation="https://www.web3d.org/specifications/x3d-4.0.xsd">
  <head>
    <component name="Shape" level="2"/>
"""


def rows(v, digits=5):
    return " ".join(f"{x:.{digits}g}" for x in np.asarray(v).ravel())


def picture(colors):
    """Linear colours (h, w, 3), first row at the top, as a PNG inside a url field."""
    c = np.clip(colors, 0, 1)
    c = np.where(c <= 0.0031308, 12.92 * c, 1.055 * c ** (1 / 2.4) - 0.055)
    data = io.BytesIO()
    Image.fromarray((c * 255 + 0.5).astype(np.uint8)).save(data, "PNG")
    return "&quot;data:image/png;base64," + base64.b64encode(data.getvalue()).decode() + "&quot;"


def still_parts(name):
    """The shot's viewpoint, lights and unmoving shapes from the crossed file, so both files agree."""
    root = etree.parse(os.path.join(LIVE, name + ".x3d")).getroot()
    return root.find("Scene")


def text(node):
    return etree.tostring(node, encoding="unicode").strip().replace(' xmlns:xsd="http://www.w3.org/2001/XMLSchema-instance"', "")


def frame(name, body, seconds, moves):
    about = stage.case(name)[1]
    scene = still_parts(name)
    front = [text(n) for n in scene if n.tag in ("NavigationInfo", "Background", "Viewpoint", "DirectionalLight")]
    esc = lambda s: str(s).replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;")  # noqa: E731
    meta = "".join(f'    <meta name="{k}" content="{esc(v)}"/>\n' for k, v in (("title", about["title"]), ("source", about["source"]), ("rights", about["licence"]), ("generator", "x3d.STEM scivis/play.py")))
    path = os.path.join(LIVE, name + "-play.x3d")
    with open(path, "w", encoding="utf-8") as f:
        f.write(HEAD + meta + "  </head>\n  <Scene>\n" + "\n".join(front))
        f.write(f"\n<TimeSensor DEF='Clock' cycleInterval='{seconds:g}' loop='true'/>\n" + body + "\n" + moves + "\n  </Scene>\n</X3D>\n")
    print(f"{name}-play.x3d: {os.path.getsize(path) / 1e6:.2f} MB")


def flips(children, count):
    """One child after another, and the wires that turn the pages."""
    keys = rows(np.arange(count) / count)
    body = "<Switch DEF='Pages' whichChoice='0'>" + "\n".join(children) + "</Switch>"
    moves = f"<IntegerSequencer DEF='Turn' key='{keys}' keyValue='{' '.join(map(str, range(count)))}'/>"
    moves += "<ROUTE fromNode='Clock' fromField='fraction_changed' toNode='Turn' toField='set_fraction'/><ROUTE fromNode='Turn' fromField='value_changed' toNode='Pages' toField='whichChoice'/>"
    return body, moves


def field(z, colors, x, y, roughness):
    """One moment of a field on a grid: z[i, j] over x[i], y[j] in Blender's frame."""
    nx, ny = z.shape
    up, tint = z.T[::-1], colors.transpose(1, 0, 2)[::-1]  # rows now run along X3D's z, which is Blender's -y
    grid = f"<ElevationGrid xDimension='{nx}' zDimension='{ny}' xSpacing='{x[1] - x[0]:.7g}' zSpacing='{y[1] - y[0]:.7g}' solid='false' creaseAngle='3' height='{rows(up, 4)}'/>"
    skin = f"<Appearance><PhysicalMaterial baseColor='1 1 1' metallic='0' roughness='{roughness}'><ImageTexture containerField='baseTexture' url='{picture(tint[::-1])}'/></PhysicalMaterial></Appearance>"
    return f"<Transform translation='{x[0]:.7g} 0 {-y[-1]:.7g}'><Shape>{skin}{grid}</Shape></Transform>"


def storm():
    p = pieces.load("storm")()
    p.build(finer=1)
    from pieces.storm import RAIN

    x, y = p.x[:, 0], p.y[0]
    children = []
    for k, f in enumerate(p.fields):
        p.moment(float(k))
        children.append("<Group>" + field(p.relief(f)[:, 2].reshape(f.shape), stage.ramp(f.ravel(), RAIN).reshape(*f.shape, 3), x, y, 0.55) + coast(p) + "</Group>")
    body, moves = flips(children, len(children))
    frame("storm", body, 9, moves)


def coast(p):
    """The shoreline as lines, lying on the relief of the moment that is shown."""
    v = np.empty(len(p.shore.data.vertices) * 3, np.float32)
    p.shore.data.vertices.foreach_get("co", v)
    v = stage.yup(v.reshape(-1, 3).astype(float)[::4])
    cuts = np.where(np.linalg.norm(np.diff(v[:, [0, 2]], axis=0), axis=1) > 0.05)[0] + 1
    runs = [r[:: 2 if len(r) > 6 else 1] for r in np.split(v, cuts) if len(r) > 1]
    points = np.concatenate(runs) + [0, 0.006, 0]
    counts = " ".join(str(len(r)) for r in runs)
    return f"<Shape><Appearance><UnlitMaterial emissiveColor='1 0.93 0.78'/></Appearance><LineSet vertexCount='{counts}'><Coordinate point='{rows(points, 4)}'/></LineSet></Shape>"


def drum(every=2):
    p = pieces.load("drum")()
    p.build()
    from pieces.drum import SWING

    children = []
    for u in p.u[::every]:
        at = p.place(u).reshape(*u.shape, 3)
        c = stage.ramp(np.clip(u.ravel() / 0.030, -1, 1) / 2 + 0.5, SWING).reshape(*u.shape, 3)
        x, y = at[:, 0, 0], at[0, :, 1]
        children.append(field(at[:, ::-1, 2], c[:, ::-1], x, y[::-1], 0.35))
    body, moves = flips(children, len(children))
    rim = [text(n) for n in still_parts("drum") if n.tag == "Transform" and n.get("DEF", "").startswith("OB_Rim")]
    frame("drum", body + "".join(rim), 5, moves)


def bridge(steps=(0, 1, 2, 3, 4, 5, 6, 8, 10, 13, 18, 26, 40, 59)):
    p = pieces.load("bridge")()
    p.build(finer=1)
    from pieces.bridge import STEEL

    children = []
    for s in steps:
        v, f = p.surface(s, 1)
        at, c = stage.yup(p.place(v)), stage.ramp(v[:, 2] / p.density.shape[2], STEEL)
        children.append(
            f"<Shape><Appearance><PhysicalMaterial baseColor='1 1 1' metallic='0.35' roughness='0.4'/></Appearance><IndexedTriangleSet solid='false' index='{' '.join(map(str, f.ravel()))}'>"
            f"<Color color='{rows(c, 2)}'/><Coordinate point='{rows(at, 4)}'/></IndexedTriangleSet></Shape>"
        )
    body, moves = flips(children, len(children) + 8)
    order = [min(i, len(children) - 1) for i in range(len(children) + 8)]  # stand still on the finished bridge for a while
    moves = moves.replace(f"keyValue='{' '.join(map(str, range(len(order))))}'", f"keyValue='{' '.join(map(str, order))}'")
    frame("bridge", body, 8, moves)


def capsid():
    p = pieces.load("capsid")()
    p.build()
    scene = still_parts("capsid")
    shapes, moves = [], []
    for n in [n for n in scene if n.tag == "Transform" and "Copy_" in n.get("DEF", "")]:
        k = int(n.get("DEF").rsplit("_", 1)[1])
        out, late = stage.yup(np.array(p.out[k])), p.order[k]
        keys = [0, 0.05 + 0.2 * late, 0.25 + 0.2 * late, 0.75, 1]
        gaps = [1.5, 1.5, 0, 0, 1.5]
        shapes.append(f"<Transform DEF='Fly_{k}'>{text(n)}</Transform>")
        moves.append(
            f"<PositionInterpolator DEF='Way_{k}' key='{rows(keys)}' keyValue='{rows([out * g for g in gaps])}'/>"
            f"<ROUTE fromNode='Clock' fromField='fraction_changed' toNode='Way_{k}' toField='set_fraction'/><ROUTE fromNode='Way_{k}' fromField='value_changed' toNode='Fly_{k}' toField='translation'/>"
        )
    frame("capsid", "\n".join(shapes), 12, "\n".join(moves))


ALL = {"storm": storm, "drum": drum, "bridge": bridge, "capsid": capsid}

if __name__ == "__main__":
    for name in sys.argv[1:] or ALL:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        stage.clear()
        ALL[name]()
