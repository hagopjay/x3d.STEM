#!/usr/bin/env python3 -I
"""OBrian v1 scene builder: data/obrian-v1.npz -> scenes/*.x3d (ISO X3D 4.0, Full profile).

One generator, two outputs per case:
  scenes/enso-<event>.x3d            page scene: ROUTE-driven month animation (TimeSensor -> IntegerSequencer -> Switch),
                                     VolumeData per month + SST sheet + D20 surface + equator section + wind-anomaly arrows
  scenes/mesh-<event>-<yyyy>-<mm>.x3d  Blender scene: same layers, volume replaced by marching-cubes isotherm meshes
Scene units: x = (lon-210)/5, z = -lat/5 (north is -z), y = -0.01 * depth_m  (vertical exaggeration x 5,550).
"""
import argparse, hashlib, json, os, sys
import numpy as np

SX = 5.0           # deg per unit
KY = 0.01          # units per metre of depth
SST_Y = 0.3        # the SST map floats this far above the sea surface (y=0 is the surface)
MESH_FRAMES = [("2026", 2026, 10), ("1997-98", 1997, 12), ("2010-11", 2010, 12), ("2015-16", 2015, 12)]
MON = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()

def f3(x): return f"{x:.3f}".rstrip("0").rstrip(".") if abs(x) > 1e-9 else "0"
def cmap(name):
    import matplotlib; matplotlib.use("Agg"); import matplotlib.cm as cm
    return matplotlib.colormaps[name]
RDBU = cmap("RdBu_r"); VIR = cmap("viridis_r"); RDYLBU = cmap("turbo")
def col(cm, t): return np.asarray(cm(np.clip(t, 0, 1)))[..., :3]

def X(lon): return (np.asarray(lon, float) - 210.0) / SX
def Z(lat): return -np.asarray(lat, float) / SX

def land_geometry(geojson, box=(130, 290, -30, 30)):
    """Natural Earth land -> (verts[n,3], tris, coast polylines) in scene units, clipped to the box (two clips around the dateline)."""
    import shapely.geometry as sg, shapely.affinity as sa, mapbox_earcut as ec
    from shapely.ops import unary_union
    gj = json.load(open(geojson)); geoms = [sg.shape(f["geometry"]) for f in gj["features"]]
    east = unary_union([g.intersection(sg.box(box[0], box[2], 180, box[3])) for g in geoms])
    west = unary_union([g.intersection(sg.box(-180, box[2], box[1] - 360, box[3])) for g in geoms])
    west = sa.translate(west, xoff=360)
    allg = unary_union([east, west]); polys = [allg] if allg.geom_type == "Polygon" else list(allg.geoms)
    V, T, C = [], [], []
    for p in polys:
        if p.is_empty or p.geom_type != "Polygon": continue
        rings = [np.array(p.exterior.coords)[:-1]] + [np.array(r.coords)[:-1] for r in p.interiors]
        pts = np.vstack(rings); ends = np.cumsum([len(r) for r in rings]).astype(np.uint32)
        tri = ec.triangulate_float64(pts, ends).reshape(-1, 3)
        a2 = pts[tri]; area = 0.5 * np.abs((a2[:, 1, 0] - a2[:, 0, 0]) * (a2[:, 2, 1] - a2[:, 0, 1]) - (a2[:, 2, 0] - a2[:, 0, 0]) * (a2[:, 1, 1] - a2[:, 0, 1]))
        tri = tri[area > 1e-9]                                  # collinear coast points give zero-area triangles: drop them
        b = len(V); V.extend(pts.tolist()); T.extend((tri + b).tolist())
        for r in rings: C.append(np.vstack([r, r[:1]]))
    return np.array(V), np.array(T), C

def tf_xml(fn):
    o = []
    for v in range(256):
        r, g, b, a = fn(v); o.append("0x%02x%02x%02x%02x" % (int(r * 255 + .5), int(g * 255 + .5), int(b * 255 + .5), int(a * 255 + .5)))
    return ("<OpacityMapVolumeStyle><PixelTexture containerField='transferFunction' repeatS='false' repeatT='false' image='256 1 4 " + " ".join(o) + "'/></OpacityMapVolumeStyle>")

def anom_tf(v):
    a = (v - 128) / 16.0                                # deg C anomaly
    r, g, b = RDBU(0.5 + np.clip(a, -5, 5) / 10.0)[:3]
    al = 0.0 if abs(a) < 0.8 else min(0.85, 0.12 + 0.13 * (abs(a) - 0.8))
    return r, g, b, al

def volume_uniform(Tq, Tcq, lev):
    """native 26 levels -> uniform 10 m (5..295 m, 30 levels) by linear interpolation along depth; returns (anomaly voxel uint8, T float)"""
    T = Tq.astype(np.float32) / 8.0; Tc = Tcq.astype(np.float32) / 8.0
    zu = np.arange(5, 300, 10.0)
    def rs(A):
        out = np.empty((len(zu),) + A.shape[1:], np.float32)
        for j in range(A.shape[1]):
            for i in range(A.shape[2]):
                c = A[:, j, i]
                out[:, j, i] = np.interp(zu, lev[:len(c)], c) if np.isfinite(c).all() and c.max() > 0 else np.nan
        return out
    Tn, Tcn = T[:26].copy(), Tc[:26].copy()
    for A in (Tn, Tcn): A[A == 0] = np.nan                # q==0 means NaN-ish (land); mask
    return rs(Tn), rs(Tcn), zu

def frame_sst(sst_anom, slat, slon, fill=True):
    from scipy import ndimage
    a = sst_anom.copy(); bad = a < -90
    if bad.any():
        idx = ndimage.distance_transform_edt(bad, return_distances=False, return_indices=True)
        a = a[tuple(idx)]
    ny, nx = a.shape; c = col(RDBU, 0.5 + np.clip(a, -3, 3) / 6.0)
    return (f"<Transform translation='{f3(X(slon[0]))} {SST_Y} {f3(Z(slat[0]))}'><Shape><Appearance><Material diffuseColor='1 1 1' specularColor='.05 .05 .05' transparency='.5'/></Appearance>"
            f"<ElevationGrid xDimension='{nx}' zDimension='{ny}' xSpacing='{f3(2/SX)}' zSpacing='{f3(2/SX)}' solid='false' colorPerVertex='true' creaseAngle='1.5' height='{' '.join(['0']*(nx*ny))}'>"
            f"<Color color='{', '.join(' '.join(f3(v) for v in p) for p in c.reshape(-1, 3))}'/></ElevationGrid></Shape></Transform>"), a

def frame_d20(D, lev):
    from scipy import ndimage
    ny, nx = D.shape; d = D.copy(); bad = np.isnan(d)
    if bad.any() and not bad.all():                                      # display only: land cells take the nearest ocean depth
        idx = ndimage.distance_transform_edt(bad, return_distances=False, return_indices=True); d = d[tuple(idx)]
    d = np.nan_to_num(d, nan=0.0)
    h = (-KY * d).ravel(); c = col(VIR, np.clip(d / 250.0, 0, 1)).reshape(-1, 3)
    return (f"<Transform translation='{f3(X(130))} 0 {f3(Z(10))}'><Shape><Appearance><Material diffuseColor='1 1 1' specularColor='.35 .35 .4' shininess='.5'/></Appearance>"
            f"<ElevationGrid xDimension='{nx}' zDimension='{ny}' xSpacing='{f3(2/SX)}' zSpacing='{f3(1/SX)}' solid='false' colorPerVertex='true' creaseAngle='1.2' height='{' '.join(f3(v) for v in h)}'>"
            f"<Color color='{', '.join(' '.join(f3(v) for v in p) for p in c)}'/></ElevationGrid></Shape></Transform>")

def frame_section(Tq, D, lev, lat_index=10):
    Tq0 = Tq[:26, lat_index, :]; T = Tq0.astype(np.float32) / 8.0                    # (lev, 80); q==0 marks land
    nl, nx = T.shape; lon = 130 + 2 * np.arange(nx); ok = Tq0 > 0
    pts, cs = [], []
    for k in range(nl):
        for i in range(nx):
            pts.append(f"{f3(X(lon[i]))} {f3(-KY*lev[k])} 0"); cs.append(" ".join(f3(v) for v in col(RDYLBU, (T[k, i] - 8) / 23.0)))
    ci = []
    for k in range(nl - 1):
        for i in range(nx - 1):
            if ok[k, i] and ok[k + 1, i] and ok[k, i + 1] and ok[k + 1, i + 1]:
                a = k * nx + i; ci += [a, a + nx, a + nx + 1, a + 1, -1]
    segs, cur = [], []
    for i in range(nx):
        d = D[lat_index, i]
        if np.isfinite(d) and d > 0 and ok[0, i]: cur.append(i)
        elif cur: segs.append(cur); cur = []
    if cur: segs.append(cur)
    lp, li = [], []
    for sg in segs:
        base = len(lp)
        for i in sg: lp.append(f"{f3(X(lon[i]))} {f3(-KY*D[lat_index, i] + 0.012)} 0.03")
        li += list(range(base, base + len(sg))) + [-1]
    return (f"<Shape><Appearance><Material diffuseColor='1 1 1' emissiveColor='.15 .15 .15'/></Appearance><IndexedFaceSet solid='false' colorPerVertex='true' coordIndex='{' '.join(map(str, ci))}'>"
            f"<Coordinate point='{', '.join(pts)}'/><Color color='{', '.join(cs)}'/></IndexedFaceSet></Shape>"
            f"<Shape><Appearance><Material emissiveColor='1 1 1' diffuseColor='0 0 0'/></Appearance><IndexedLineSet coordIndex='{' '.join(map(str, li))}'><Coordinate point='{', '.join(lp)}'/></IndexedLineSet></Shape>")

def frame_wind(u, v, wlat, wlon, scale=0.22):
    P, C, I = [], [], []; n = 0
    for j in range(0, len(wlat), 2):
        for i in range(0, len(wlon), 2):
            if abs(wlat[j]) > 20: continue
            uu, vv = float(u[j, i]), float(v[j, i]); sp = float(np.hypot(uu, vv))
            if sp < 0.4: continue
            x0, z0 = X(wlon[i]), Z(wlat[j]); dx, dz = uu * scale, -vv * scale; L = np.hypot(dx, dz)
            x1, z1 = x0 + dx, z0 + dz; ex, ez = dx / L, dz / L; h = min(0.35, 0.3 * L)
            ax, az = x1 - h * (ex * .87 - ez * .5), z1 - h * (ez * .87 + ex * .5); bx, bz = x1 - h * (ex * .87 + ez * .5), z1 - h * (ez * .87 - ex * .5)
            c = " ".join(f3(t) for t in (1.0, 1.0 - min(1, sp / 8.0) * .55, 1.0 - min(1, sp / 8.0)))
            for p in ((x0, z0), (x1, z1), (ax, az), (bx, bz)): P.append(f"{f3(p[0])} {f3(SST_Y+.6)} {f3(p[1])}"); C.append(c)
            I += [n, n + 1, -1, n + 1, n + 2, -1, n + 1, n + 3, -1]; n += 4
    if not P: return None
    return (f"<Shape><Appearance><Material emissiveColor='1 1 1' diffuseColor='0 0 0'/></Appearance><IndexedLineSet colorPerVertex='true' coordIndex='{' '.join(map(str, I))}'>"
            f"<Coordinate point='{', '.join(P)}'/><Color color='{', '.join(C)}'/></IndexedLineSet></Shape>")

def vol_xml(anom_vox):
    """anom_vox (30 depth, 21 lat, 80 lon) uint8 -> VolumeData; y index 0 = deepest, z index 0 = north"""
    nd, ny, nx = anom_vox.shape
    arr = anom_vox[::-1, ::-1, :]                                              # (depth rev -> y up, lat rev -> north first)
    # image order: x fastest, then y(depth, bottom first), then z(north first)
    px = np.transpose(arr, (1, 0, 2)).ravel()                                  # z(lat), y(depth), x(lon)
    return (f"<Transform translation='0 {f3(-KY*150)} 0'><VolumeData dimensions='{f3(160/SX)} {f3(KY*300)} {f3(20/SX)}'>{tf_xml(anom_tf)}"
            f"<PixelTexture3D containerField='voxels' repeatS='false' repeatT='false' repeatR='false' image='1 {nx} {nd} {ny} {' '.join(map(str, px.tolist()))}'/></VolumeData></Transform>")

def iso_meshes(Tu, Tcu, zu):
    """marching cubes: 28C warm pool (opaque amber), +2C and -2C anomaly shells (red / blue) -> X3D shapes"""
    from skimage import measure
    out = []; stats = {}
    A = Tu - Tcu
    for name, vol, lvl, colr, tr in (("warm28", Tu, 28.0, "1 .62 .1", .25), ("pos2", A, 2.0, ".85 .15 .12", .35), ("neg2", A, -2.0, ".1 .35 .9", .35)):
        v = np.nan_to_num(vol, nan=0.0)
        if not (v.max() > lvl > v.min()): continue
        try: verts, faces, nrm, _ = measure.marching_cubes(v, level=lvl, spacing=(1, 1, 1), allow_degenerate=False)
        except Exception: continue
        # verts index (depth, lat, lon) -> scene
        d, la, lo = verts[:, 0], verts[:, 1], verts[:, 2]
        x = X(130 + 2 * lo); y = -KY * (5 + 10 * d - 5 + 0); z = Z(10 - la)           # depth index 0 -> 5 m
        y = -KY * (5 + 10 * d)
        pts = ", ".join(f"{f3(a)} {f3(b)} {f3(c)}" for a, b, c in zip(x, y, z))
        out.append(f"<Shape DEF='{name}'><Appearance><Material diffuseColor='{colr}' transparency='{tr}' specularColor='.4 .4 .4' shininess='.6'/></Appearance>"
                   f"<IndexedFaceSet solid='false' creaseAngle='1' coordIndex='{' '.join(f'{a} {b} {c} -1' for a, b, c in faces)}'><Coordinate point='{pts}'/></IndexedFaceSet></Shape>")
        stats[name] = {"verts": int(len(verts)), "faces": int(len(faces))}
    return "".join(out), stats

def land_xml(L):
    V, T, C = L
    P = ", ".join(f"{f3(X(v[0]))} {f3(SST_Y+.03)} {f3(Z(v[1]))}" for v in V); ci = " ".join(f"{a} {b} {c} -1" for a, b, c in T)
    cp, ci2, n = [], [], 0
    for r in C:
        for p in r: cp.append(f"{f3(X(p[0]))} {f3(SST_Y+.05)} {f3(Z(p[1]))}")
        ci2 += list(range(n, n + len(r))) + [-1]; n += len(r)
    return (f"<Shape DEF='Land'><Appearance><Material diffuseColor='.30 .34 .24' specularColor='0 0 0'/></Appearance><IndexedFaceSet solid='false' coordIndex='{ci}'><Coordinate point='{P}'/></IndexedFaceSet></Shape>"
            f"<Shape DEF='Coast'><Appearance><Material emissiveColor='.9 .92 .85' diffuseColor='0 0 0'/></Appearance><IndexedLineSet coordIndex='{' '.join(map(str, ci2))}'><Coordinate point='{', '.join(cp)}'/></IndexedLineSet></Shape>")

def nino_box():
    xs = [X(190), X(240)]; zs = [Z(5), Z(-5)]
    p = [(xs[0], zs[0]), (xs[1], zs[0]), (xs[1], zs[1]), (xs[0], zs[1])]
    pts = ", ".join(f"{f3(a)} {f3(SST_Y+.07)} {f3(b)}" for a, b in p)
    return f"<Shape DEF='Nino34Box'><Appearance><Material emissiveColor='1 .9 .1' diffuseColor='0 0 0'/></Appearance><IndexedLineSet coordIndex='0 1 2 3 0 -1'><Coordinate point='{pts}'/></IndexedLineSet></Shape>"

def look(pos, target):
    """X3D orientation (axis angle) for a camera at pos looking at target, +Y up."""
    d = np.array(target, float) - np.array(pos, float); d /= np.linalg.norm(d)
    yaw = np.arctan2(-d[0], -d[2]); pitch = np.arcsin(d[1])
    qy = np.array([np.cos(yaw / 2), 0, np.sin(yaw / 2), 0]); qx = np.array([np.cos(pitch / 2), np.sin(pitch / 2), 0, 0])
    w1, x1, y1, z1 = qy; w2, x2, y2, z2 = qx
    q = np.array([w1*w2 - x1*x2 - y1*y2 - z1*z2, w1*x2 + x1*w2 + y1*z2 - z1*y2, w1*y2 - x1*z2 + y1*w2 + z1*x2, w1*z2 + x1*y2 - y1*x2 + z1*w2])
    ang = 2 * np.arccos(np.clip(q[0], -1, 1)); sn = np.sqrt(max(1e-12, 1 - q[0] ** 2))
    ax = q[1:] / sn if ang > 1e-6 else np.array([0, 1, 0.0])
    return f"{f3(ax[0])} {f3(ax[1])} {f3(ax[2])} {f3(ang)}"

VPS = [("Overview", (-4, 7.5, 25), (0, -.8, 0)), ("Equator", (0, -1.4, 21), (0, -1.4, 0)), ("Nino34", (5, 6, 9), (3, -.6, 0)),
       ("WestPacific", (-18, 4, 9), (-11, -1, 0)), ("EastPacific", (15, 4, 9), (9, -1, 0)), ("Top", (0, 30, 0.01), (0, 0, 0))]
def viewpoints():
    return "".join(f"<Viewpoint DEF='{n}' description='{d}' position='{f3(p[0])} {f3(p[1])} {f3(p[2])}' orientation='{look(p, t)}' fieldOfView='.8'/>" for (n, p, t), d in zip(VPS, ["Overview", "Equator section", "Nino 3.4 region", "West Pacific warm pool", "East Pacific cold tongue", "Top"]))

def provenance(man, extra):
    info = ['"NOAA GODAS pottmp (NCEP), NOAA ERSST v5 (NCEI), NCEP/NCAR Reanalysis 1 sig995 wind, CPC ONI"',
            f'"anomaly baseline {man["baseline_years"][0]}-{man["baseline_years"][-1]} (n={man["baseline_n"]})"',
            '"vertical exaggeration x5550; land: Natural Earth 50m (public domain)"', '"OBrian, in memory of James J. OBrien (1935-2016), FSU"'] + extra
    return " ".join(info)

def build(z, man, event, land, volume=True, frames_idx=None, title="", mesh_only=False):
    ev = z["f_ev"]; idx = [i for i in range(len(ev)) if ev[i] == event] if frames_idx is None else frames_idx
    lev = z["lev"]; n = len(idx)
    S, D, SEC, W, VOL, wind_ok = [], [], [], [], [], []
    iso_stats = {}
    for k, i in enumerate(idx):
        s, _ = frame_sst(z["f_sst_anom"][i], z["slat"], z["slon"]); S.append(s)
        D.append(frame_d20(z["f_D20"][i], lev)); SEC.append(frame_section(z["f_T_q"][i], z["f_D20"][i], lev))
        w = frame_wind(z["f_u"][i], z["f_v"][i], z["wlat"], z["wlon"]) if z["f_wind_ok"][i] else None
        W.append(w or "<WorldInfo info='\"no wind file for this month (NCEP/NCAR R1 monthly file ends Feb 2026)\"'/>"); wind_ok.append(bool(w))
        Tu, Tcu, zu = volume_uniform(z["f_T_q"][i], z["clim_T_q"][int(z["f_m"][i]) - 1], lev)
        a = np.clip(np.round(128 + (np.nan_to_num(Tu - Tcu, nan=0.0)) * 16), 0, 255).astype(np.uint8)
        if mesh_only:
            m, st = iso_meshes(Tu, Tcu, zu); VOL.append(m); iso_stats[f"{z['f_y'][i]}-{z['f_m'][i]:02d}"] = st
        elif volume: VOL.append(vol_xml(a))
    sw = lambda name, items: f"<Switch DEF='{name}' whichChoice='{n-1}'>{''.join(f'<Group>{x}</Group>' for x in items)}</Switch>"
    layer = lambda name, inner: f"<Switch DEF='Layer_{name}' whichChoice='0'><Group>{inner}</Group></Switch>"
    labels = ", ".join(f'"{MON[int(z["f_m"][i])-1]} {int(z["f_y"][i])}"' for i in idx)
    head = ("<?xml version='1.0' encoding='UTF-8'?>\n<X3D profile='Full' version='4.0' xmlns:xsd='http://www.w3.org/2001/XMLSchema-instance' xsd:noNamespaceSchemaLocation='https://www.web3d.org/specifications/x3d-4.0.xsd'>"
            f"<head><meta name='title' content='OBrian v1: {title}'/><meta name='description' content='Real NOAA ocean and wind data for the tropical Pacific, as plain X3D'/><meta name='generator' content='x3d.STEM studies/obrian/v1/build/build_scenes.py'/></head><Scene>")
    wi = f"<WorldInfo title='OBrian v1 {title}' info='{provenance(man, [chr(34)+'months: '+', '.join(MON[int(z['f_m'][i])-1]+' '+str(int(z['f_y'][i])) for i in idx)+chr(34)])}'/>"
    nav = "<NavigationInfo type='\"EXAMINE\" \"ANY\"' headlight='true' transitionType='\"ANIMATE\"' transitionTime='1.6'/><Background skyColor='.01 .02 .05 .02 .05 .12' skyAngle='1.5' groundColor='.01 .02 .05 .01 .02 .05' groundAngle='1.5708'/>"
    lights = "<DirectionalLight direction='-.3 -1 -.4' intensity='.55'/>"
    ocean_floor = ""
    anim = ""
    if not mesh_only and n > 1:
        anim = (f"<TimeSensor DEF='Clock' cycleInterval='{max(8, n*1.2):.1f}' loop='true' enabled='false'/><IntegerSequencer DEF='Seq' key='{' '.join(f3(j/(n-1)) for j in range(n))}' keyValue='{' '.join(map(str, range(n)))}'/>"
                "<ROUTE fromNode='Clock' fromField='fraction_changed' toNode='Seq' toField='set_fraction'/>"
                + "".join(f"<ROUTE fromNode='Seq' fromField='value_changed' toNode='{sn}' toField='whichChoice'/>" for sn in ("F_SST", "F_D20", "F_SEC", "F_WIND", "F_VOL")))
    body = (layer("Land", land_xml(land)) + layer("Nino", nino_box()) + f"<Switch DEF='Layer_SST' whichChoice='0'>{sw('F_SST', S)}</Switch>"
            + f"<Switch DEF='Layer_D20' whichChoice='0'>{sw('F_D20', D)}</Switch>" + f"<Switch DEF='Layer_SEC' whichChoice='0'>{sw('F_SEC', SEC)}</Switch>"
            + f"<Switch DEF='Layer_WIND' whichChoice='0'>{sw('F_WIND', W)}</Switch>" + (f"<Switch DEF='Layer_VOL' whichChoice='0'>{sw('F_VOL', VOL)}</Switch>" if VOL else ""))
    xml = head + wi + nav + viewpoints() + lights + f"<MetadataStringHolder/>".replace("<MetadataStringHolder/>", "") + body + anim + "</Scene></X3D>"
    return xml, {"frames": n, "labels": labels, "wind_frames": wind_ok, "iso": iso_stats}

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--data", default=os.path.join(os.path.dirname(__file__), "..", "data")); ap.add_argument("--land", required=True)
    ap.add_argument("--out", default=os.path.join(os.path.dirname(__file__), "..", "scenes")); ap.add_argument("--events", default="2026,1997-98,2015-16,2010-11")
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    z = dict(np.load(os.path.join(a.data, "obrian-v1.npz"))); man = json.load(open(os.path.join(a.data, "manifest.json")))
    land = land_geometry(a.land); rec = {}
    for ev in a.events.split(","):
        if not (z["f_ev"] == ev).any(): print("skip", ev); continue
        xml, info = build(z, man, ev, land, title=ev)
        p = os.path.join(a.out, f"enso-{ev}.x3d"); open(p, "w").write(xml); h = hashlib.sha256(xml.encode()).hexdigest()
        rec[os.path.basename(p)] = {"bytes": len(xml.encode()), "sha256": h, **{k: v for k, v in info.items() if k != "labels"}}; print(p, len(xml) // 1024, "KB", info["frames"], "frames")
    for (ev, y, m) in MESH_FRAMES:
        i = [k for k in range(len(z["f_ev"])) if z["f_ev"][k] == ev and z["f_y"][k] == y and z["f_m"][k] == m]
        if not i: continue
        xml, info = build(z, man, ev, land, frames_idx=i, title=f"{MON[m-1]} {y} (mesh for Blender)", mesh_only=True)
        p = os.path.join(a.out, f"mesh-{y}-{m:02d}.x3d"); open(p, "w").write(xml)
        rec[os.path.basename(p)] = {"bytes": len(xml.encode()), "sha256": hashlib.sha256(xml.encode()).hexdigest(), "iso": info["iso"]}; print(p, len(xml) // 1024, "KB", info["iso"])
    json.dump(rec, open(os.path.join(a.out, "scene-receipts.json"), "w"), indent=1)

if __name__ == "__main__": main()
