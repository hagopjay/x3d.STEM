# OBrian v1 · the tropical Pacific as plain X3D, from real NOAA data

**OBrian** is the codename for every ocean and weather visualisation in this project, in memory of James J. O'Brien (1935-2016), Florida State University, founder of COAPS, called "Dr. El Niño" (name and dates as published by [COAPS](https://www.coaps.fsu.edu/in-memoriam-jim-o-brien); not affiliated with or endorsed by FSU, COAPS or his family).

v1 draws **the El Niño of 2026 as it is in NOAA's files** next to 1997-98, 2015-16 and the 2010-11 La Niña. It grew from two proofs of concept (`../poc/`: an idealised Holland-vortex and warm-core-eddy atlas, and a first real-data edition with ERA-Interim, ERSST v5 and a ROMS hindcast). Those stay untouched; this folder is the new version.

Live page: `index.html` (serve it: `python3 serve.py`, then http://localhost:8000/). Hosted copy: `docs/studies/obrian/v1/` on this repo's Pages site, and Demo 86 on the x3d.demo site.

## What is in the picture

| layer | data | X3D nodes |
|---|---|---|
| ocean-temperature anomaly, 0-300 m, 80 x 21 x 30 voxels | NCEP GODAS minus its 2001-2020 monthly mean | `VolumeData`, `PixelTexture3D`, `OpacityMapVolumeStyle` |
| 20 °C thermocline surface | GODAS, linear interpolation to the isotherm | `ElevationGrid` with per-vertex `Color` |
| equatorial section (lat 0) with the 20 °C line | GODAS | `IndexedFaceSet`, `IndexedLineSet` |
| sea-surface temperature anomaly map, floating 0.3 above the surface | NOAA ERSST v5 minus 2001-2020 | `ElevationGrid` |
| wind anomaly arrows (to Feb 2026) | NCEP/NCAR Reanalysis 1 sig995 | `IndexedLineSet` |
| land, Niño 3.4 box | Natural Earth 50 m, 5°S-5°N 170°W-120°W | `IndexedFaceSet`, `IndexedLineSet` |
| month animation | none: pure ROUTEs | `TimeSensor` -> `IntegerSequencer` -> `Switch.whichChoice` (five Switches) |

Scene units: x = (lon - 210°)/5, z = -lat/5 (north is -z), y = -0.01 per metre of depth (vertical exaggeration about 5,550).

## Results (each names the tool; C = ran in this build, L = read, S = suspected)

| # | result | grade | tool and environment |
|---|---|---|---|
| 1 | Oct 2026 Niño 3.4 anomaly +3.02 °C (ERSST v5, base 2001-2020) against +3.25 °C (CPC OISST); the highest monthly value in both records (ERSST 1950-, OISST 1982-). CPC's 3-month ONI (Aug-Oct 2026 +2.46) is not yet above its Dec 2015 maximum (+2.59) | C | `build/build_data.py`, numpy 2.5.3, xarray 2026.9.0, CPython 3.13.18 |
| 2 | Equatorial thermocline tilt (20 °C depth, W box 150-168°E minus E box 250-278°E, 2°S-2°N): **7.4 m in Oct 2026**, -2.0 m in Dec 1997, 66.3 m in Dec 2015, 170.8 m in the Dec 2010 La Niña, against a 2001-2020 normal of about 133 m | C | same builder, GODAS |
| 3 | ERSST Niño 3.4 against CPC OISST over 538 months: r 0.987, RMS 0.153 °C. 3-month mean against CPC ONI over 920 months: r 0.975, RMS 0.27 °C (CPC uses a moving 30-year base) | C | same builder |
| 4 | The 4 Blender mesh scenes are valid X3D 4.0 with 0 schema errors | C | x3d_mcp `validate_xml` (`receipts/validate.json` names the commit) |
| 5 | The 4 page scenes have **exactly 24 schema errors in each 24-frame file and 10 in the 2026 file, all one kind**: `containerField='transferFunction'` on the transfer-function `PixelTexture` is rejected by the 4.0 XSD, although the X3D object model gives `OpacityMapVolumeStyle` a field `transferFunction` for it, and X_ITE 16.7.1 needs the attribute (without it: "Unknown field 'texture' in node class OpacityMapVolumeStyle") | C | x3d_mcp `validate_xml`; X_ITE 16.7.1, Chromium (Playwright), SwiftShader |
| 6 | The page's witnesses recompute from the scene on screen: they caught one real bug in this build (land cells drawn as 0 m depth pulled a box mean 4.3 m off the builder's number) | C | in-page JS, X_ITE 16.7.1 |
| 7 | Blender 5.3.0 imports the mesh scenes through x3d-blender-io (meshes, vertex colours, curves) and renders them in Cycles CPU | C | bpy 5.3.0 (pip), Cycles CPU, OpenImageDenoise; `blender/render_obrian.py`, `blender/shots.json` |
| 8 | Frame rates, GPU behaviour, three.js and Babylon renderings | S | not measured; software GL only |

## Rebuild

```bash
# data: fetches from NOAA PSL THREDDS (OPeNDAP) into RAW; about 2 min per GODAS year, run one process per year
python3 -I build/build_data.py --raw RAW          # -> data/obrian-v1.npz, data/manifest.json, data/page-data.json
python3 -I build/build_scenes.py --land ne_50m_land.geojson   # -> scenes/enso-*.x3d, scenes/mesh-*.x3d, scenes/scene-receipts.json
python3 -I build/validate_scenes.py               # needs X3D_MCP_SRC (x3d_mcp/src), lxml, jsonschema -> receipts/validate.json
python3 blender/render_obrian.py scenes/mesh-2026-10.x3d OUT TAG --shots hero,equator   # needs bpy and X3D_BLENDER_IO
```

`build/fetch_godas.py` shows the subset request (28 levels, lat -11.2..10.2, lon 129.5..289.5). Do not fetch with four concurrent threads: netCDF4 over OPeNDAP hung on this host; one process per year, two at a time, worked.

## Honest limits

Monthly means of an assimilation product and a reconstruction, not observations; 2026 months are near-real-time and may be revised; anomalies use 2001-2020, not CPC's moving base; GODAS is decimated to 2° x 1° x 10 m; the wind file ends Feb 2026; vertical scale exaggerated; X_ITE tested on software GL only (no frame rate claimed); Blender stills are staged renders of mesh variants, not frames from a browser. Nothing here is a forecast.

Data attribution, citations and the takedown route: [DATA-ATTRIBUTION.md](DATA-ATTRIBUTION.md).
