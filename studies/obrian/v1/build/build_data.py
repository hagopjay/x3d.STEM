#!/usr/bin/env python3 -I
"""OBrian v1 data builder: NOAA public-domain feeds -> compact derived arrays.

Reads (all NOAA, US-government works, see DATA-ATTRIBUTION.md):
  GODAS pottmp (NCEP, monthly, 1/3 deg lat x 1 deg lon x 40 levels)  via PSL THREDDS/OPeNDAP
  ERSST v5 sst (NCEI, monthly, 2 deg)                                  via PSL THREDDS/OPeNDAP
  NCEP/NCAR Reanalysis 1 sig995 u,v wind (monthly, 2.5 deg)            via PSL THREDDS/OPeNDAP
  CPC oni.ascii.txt                                                    https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt
Writes ../data/obrian-v1.npz and ../data/manifest.json

Usage: build_data.py --raw RAWDIR [--fetch]    (--fetch downloads what is missing into RAWDIR)
Baseline for every anomaly is BASE_YEARS below (stated on the page).
"""
import argparse, hashlib, json, os, sys, datetime
import numpy as np

BASE_YEARS = list(range(2001, 2021))           # anomaly baseline, all three feeds
LON0, LON1 = 130.0, 290.0                       # tropical Pacific box shown
EVENTS = {"1997-98": (1997, 1, 1998, 12), "2010-11": (2010, 1, 2011, 12),
          "2015-16": (2015, 1, 2016, 12), "2026": (2026, 1, 2026, 10)}
GODAS_LEVELS_KEEP = 26                          # top 26 levels: 5 m .. 303 m
VOL_LEVELS = 26

def sha(b): return hashlib.sha256(b).hexdigest()
def sha_arr(a): return sha(np.ascontiguousarray(a).tobytes())

def godas_year(raw, y):
    p = os.path.join(raw, f"godas_{y}.npy")
    if not os.path.exists(p): return None
    return np.load(p) - 273.15                   # (t, lev, lat, lon) deg C

def bin_godas(T, lat, lon):
    """(t,lev,lat,lon) -> (t,lev,21,80): lon 2-deg cell means centred 130..288, lat 1-deg cells -10..10 (nanmean)."""
    nt, nl = T.shape[:2]
    lon_edges = np.arange(129.0, 291.0, 2.0)[:81]            # 129,131,..,289 -> 80 cells centred 130..288
    lat_c = np.arange(-10, 11, 1.0)
    out = np.full((nt, nl, 21, 80), np.nan, dtype=np.float32)
    li = np.digitize(lon, lon_edges) - 1
    for k, c in enumerate(lat_c):
        m = (lat >= c - .5) & (lat < c + .5)
        if not m.any(): continue
        a = T[:, :, m, :]
        for i in range(80):
            sel = li == i
            if sel.any():
                with np.errstate(all="ignore"):
                    out[:, :, k, i] = np.nanmean(a[..., sel].reshape(nt, nl, -1), axis=2)
    return out

def d20(T, levels):
    """Depth of the 20 C isotherm (m) per column; T (lev,lat,lon), top->down. 0 if surface <20; NaN if never reaches 20 (land)."""
    nl, ny, nx = T.shape
    out = np.full((ny, nx), np.nan, dtype=np.float32)
    for j in range(ny):
        for i in range(nx):
            c = T[:, j, i]
            if np.isnan(c).all(): continue
            ok = ~np.isnan(c)
            if c[ok][0] < 20: out[j, i] = 0.0; continue
            idx = np.where(ok & (c < 20))[0]
            if len(idx) == 0: out[j, i] = levels[ok][-1]; continue
            k = idx[0]
            if k == 0 or np.isnan(c[k - 1]): out[j, i] = levels[k]; continue
            f = (c[k - 1] - 20) / (c[k - 1] - c[k]); out[j, i] = levels[k - 1] + f * (levels[k] - levels[k - 1])
    return out

def nino34(sst_anom, lat, lon):
    la = (lat >= -5) & (lat <= 5); lo = (lon >= 190) & (lon <= 240)
    a = sst_anom[:, la][:, :, lo]; w = np.cos(np.deg2rad(lat[la]))[None, :, None] * np.ones_like(a)
    m = ~np.isnan(a)
    return (np.where(m, a, 0) * w).sum((1, 2)) / (w * m).sum((1, 2))

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--raw", required=True); ap.add_argument("--out", default=os.path.join(os.path.dirname(__file__), "..", "data"))
    ap.add_argument("--events", default=",".join(EVENTS)); ap.add_argument("--allow-short-baseline", action="store_true", help="use only the baseline years present (records n)")
    a = ap.parse_args()
    import xarray as xr
    axes = np.load(os.path.join(a.raw, "godas_axes.npz")); glat, glon, glev = axes["lat"], axes["lon"], axes["level"][:28]
    # ---- GODAS climatology
    have = [y for y in BASE_YEARS if os.path.exists(os.path.join(a.raw, f"godas_{y}.npy"))]
    if len(have) < len(BASE_YEARS) and not a.allow_short_baseline:
        sys.exit(f"missing GODAS baseline years {sorted(set(BASE_YEARS)-set(have))}")
    clim = np.zeros((12, 28, 21, 80)); cnt = 0
    for y in have:
        clim += bin_godas(godas_year(a.raw, y), glat, glon); cnt += 1
    clim = (clim / cnt).astype(np.float32)
    lev = glev.astype(np.float32)
    # ---- ERSST + Nino3.4
    es = xr.open_dataset(os.path.join(a.raw, "ersst_pac.nc")); sst = es.sst
    sst_land = np.isnan(sst.isel(time=0).values)
    t = sst.time.values.astype("datetime64[M]"); yr = t.astype("datetime64[Y]").astype(int) + 1970; mo = t.astype(int) % 12
    bm = np.isin(yr, BASE_YEARS)
    sclim = np.stack([np.nanmean(sst.values[bm & (mo == m)], 0) for m in range(12)])
    sanom_all = sst.values - sclim[mo]
    n34 = nino34(sanom_all, sst.lat.values, sst.lon.values)
    s = np.where(yr >= 1950)[0]
    n34_year = yr[s]; n34_mon = mo[s] + 1; n34_val = n34[s].astype(np.float32)
    # 3-month centred mean as the page's ONI-like series
    n34_3m = np.convolve(n34_val, np.ones(3) / 3, mode="same"); n34_3m[0] = n34_3m[-1] = np.nan
    # ---- CPC ONI (reference, independent)
    oni = {}
    for ln in open(os.path.join(a.raw, "oni.txt")).read().split("\n")[1:]:
        p = ln.split()
        if len(p) == 4:
            seas, y, tot, an = p[0], int(p[1]), float(p[2]), float(p[3])
            names = "DJF JFM FMA MAM AMJ MJJ JJA JAS ASO SON OND NDJ".split(); cm = names.index(seas) + 1   # centre month = index+1 (DJF centre Jan)
            yy = y + (1 if seas == "NDJ" and False else 0)
            oni[(y, cm)] = (tot, an)
    sstoi = {}
    for ln in open(os.path.join(a.raw, "sstoi.indices")).read().split("\n")[1:]:
        q = ln.split()
        if len(q) == 10: sstoi[(int(q[0]), int(q[1]))] = (float(q[8]), float(q[9]))
    # ---- frames
    ssel_lat = (sst.lat.values <= 30) & (sst.lat.values >= -30); ssel_lon = (sst.lon.values >= LON0) & (sst.lon.values <= LON1)
    slat = sst.lat.values[ssel_lat]; slon = sst.lon.values[ssel_lon]
    wu = xr.open_dataset(os.path.join(a.raw, "uwnd.sig995.mon.mean_pac.nc")).uwnd; wv = xr.open_dataset(os.path.join(a.raw, "vwnd.sig995.mon.mean_pac.nc")).vwnd
    wt = wu.time.values.astype("datetime64[M]"); wyr = wt.astype("datetime64[Y]").astype(int) + 1970; wmo = wt.astype(int) % 12
    wb = np.isin(wyr, BASE_YEARS)
    uclim = np.stack([wu.values[wb & (wmo == m)].mean(0) for m in range(12)]); vclim = np.stack([wv.values[wb & (wmo == m)].mean(0) for m in range(12)])
    wl = (wu.lat.values <= 30) & (wu.lat.values >= -30); wlo = (wu.lon.values >= LON0) & (wu.lon.values <= LON1)
    out = {"lev": lev, "slat": slat, "slon": slon, "wlat": wu.lat.values[wl], "wlon": wu.lon.values[wlo],
           "clim_T_q": np.round(clim * 8).clip(0, 255).astype(np.uint8), "sst_land": sst_land[ssel_lat][:, ssel_lon],
           "n34_year": n34_year.astype(np.int16), "n34_mon": n34_mon.astype(np.int8), "n34": n34_val, "n34_3m": n34_3m.astype(np.float32)}
    frames = []
    for ev, (y0, m0, y1, m1) in [(k, EVENTS[k]) for k in a.events.split(',')]:
        y, m = y0, m0
        while (y, m) <= (y1, m1):
            G = godas_year(a.raw, y)
            if G is None or m > G.shape[0]:
                y, m = y + 1, 1; continue
            T = bin_godas(G[m - 1:m], glat, glon)[0]                   # (lev,21,80)
            D = d20(T, lev); Dc = d20(clim[m - 1], lev)
            ti = np.where((yr == y) & (mo == m - 1))[0]
            sa = sanom_all[ti[0]][ssel_lat][:, ssel_lon] if len(ti) else None
            wi = np.where((wyr == y) & (wmo == m - 1))[0]
            if len(wi):
                u = wu.values[wi[0]] - uclim[m - 1]; v = wv.values[wi[0]] - vclim[m - 1]
                u = u[wl][:, wlo]; v = v[wl][:, wlo]
            else: u = v = None
            n3 = n34[ti[0]] if len(ti) else np.nan
            f = {"ev": ev, "y": y, "m": m, "T_q": np.round(np.nan_to_num(T, nan=0.0) * 8).clip(0, 255).astype(np.uint8), "D20": D, "D20clim": Dc, "sst_anom": sa, "u": u, "v": v, "nino34": float(n3)}
            frames.append(f)
            m += 1
            if m > 12: m = 1; y += 1
    # pack frames
    for k in ("T_q", "D20", "D20clim"): out["f_" + k] = np.stack([f[k] for f in frames])
    out["f_sst_anom"] = np.stack([np.nan_to_num(f["sst_anom"], nan=-99).astype(np.float32) for f in frames])
    out["f_wind_ok"] = np.array([f["u"] is not None for f in frames])
    out["f_u"] = np.stack([f["u"] if f["u"] is not None else np.zeros((25, 65), np.float32) for f in frames]).astype(np.float32)
    out["f_v"] = np.stack([f["v"] if f["v"] is not None else np.zeros((25, 65), np.float32) for f in frames]).astype(np.float32)
    out["f_ev"] = np.array([f["ev"] for f in frames]); out["f_y"] = np.array([f["y"] for f in frames], np.int16); out["f_m"] = np.array([f["m"] for f in frames], np.int8)
    out["f_nino34"] = np.array([f["nino34"] for f in frames], np.float32)
    # CPC reference list aligned to the series
    out["cpc_anom"] = np.array([oni.get((int(y), int(m)), (np.nan, np.nan))[1] for y, m in zip(n34_year, n34_mon)], np.float32)
    out["oisst_n34"] = np.array([sstoi.get((int(y), int(m)), (np.nan, np.nan))[1] for y, m in zip(n34_year, n34_mon)], np.float32)
    os.makedirs(a.out, exist_ok=True)
    # ---- page-data.json: everything the page charts and its witnesses need (derived, small)
    r1 = lambda v: None if (v is None or not np.isfinite(v)) else round(float(v), 2)
    def box(D, c0, c1):
        a = D[8:13, c0:c1]; a = a[np.isfinite(a) & (a > 0)]   # land / surface<20C cells are not depths
        return float(a.mean())
    pf = []
    for i, f in enumerate(frames):
        D = f["D20"]; Dc = f["D20clim"]
        pf.append({"ev": f["ev"], "y": f["y"], "m": f["m"], "nino34": r1(f["nino34"]), "oisst_nino34": r1(sstoi.get((f["y"], f["m"]), (0, np.nan))[1]),
                   "d20_eq": [None if not np.isfinite(v) else round(float(v), 1) for v in D[10]], "d20_eq_clim": [None if not np.isfinite(v) else round(float(v), 1) for v in Dc[10]],
                   "d20_west": round(box(D, 10, 20), 1), "d20_east": round(box(D, 60, 75), 1), "d20_west_clim": round(box(Dc, 10, 20), 1), "d20_east_clim": round(box(Dc, 60, 75), 1),
                   "wind": bool(f["u"] is not None),
                   "uwind_nino4_anom": None if f["u"] is None else r1(np.mean(f["u"][10:15, 14:35]))})
    dd = ~np.isnan(out["cpc_anom"]) & ~np.isnan(n34_3m)
    de = ~np.isnan(out["oisst_n34"])
    ctrl = float(np.mean(n34_val[np.isin(n34_year, BASE_YEARS)]))
    pdata = {"built": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "baseline": [BASE_YEARS[0], BASE_YEARS[-1]], "baseline_n": len(have),
             "n34": {"year0": int(n34_year[0]), "mon0": int(n34_mon[0]), "ers": [r1(v) for v in n34_val], "cpc_oni": [r1(v) for v in out["cpc_anom"]], "oisst": [r1(v) for v in out["oisst_n34"]]},
             "frames": pf,
             "xcheck": {"oni_rms": round(float(np.sqrt(np.mean((n34_3m[dd] - out["cpc_anom"][dd]) ** 2))), 3), "oni_r": round(float(np.corrcoef(n34_3m[dd], out["cpc_anom"][dd])[0, 1]), 4), "oni_n": int(dd.sum()),
                        "oisst_rms": round(float(np.sqrt(np.mean((n34_val[de] - out["oisst_n34"][de]) ** 2))), 3), "oisst_r": round(float(np.corrcoef(n34_val[de], out["oisst_n34"][de])[0, 1]), 4), "oisst_n": int(de.sum()),
                        "baseline_mean_n34": round(ctrl, 4)},
             "levels_m": [float(x) for x in lev], "wind_note": "NCEP/NCAR R1 monthly file ended " + str(wt[-1])}
    json.dump(pdata, open(os.path.join(a.out, "page-data.json"), "w"), separators=(",", ":"))
    np.savez_compressed(os.path.join(a.out, "obrian-v1.npz"), **out)
    man = {"built": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "baseline_years": have, "baseline_n": len(have), "lon_box": [LON0, LON1],
           "godas_levels_m": [float(x) for x in lev], "frames": [{"ev": f["ev"], "y": f["y"], "m": f["m"], "wind": f["u"] is not None} for f in frames],
           "sha256": {k: sha_arr(v) for k, v in out.items()}, "numpy": np.__version__, "xarray": xr.__version__, "python": sys.version.split()[0]}
    json.dump(man, open(os.path.join(a.out, "manifest.json"), "w"), indent=1)
    print("frames", len(frames), "baseline n", len(have), "npz bytes", os.path.getsize(os.path.join(a.out, "obrian-v1.npz")))

if __name__ == "__main__": main()
