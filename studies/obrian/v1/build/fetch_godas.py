#!/usr/bin/env python3 -I
"""Fetch one year of GODAS potential temperature (tropical Pacific subset) into RAW/godas_YYYY.npy.
Usage: fetch_godas.py YEAR RAWDIR   (one process per year; do not use threads)   Also writes RAW/godas_axes.npz for 1997."""
import sys, numpy as np, xarray as xr
y = int(sys.argv[1]); raw = sys.argv[2]
ds = xr.open_dataset(f"https://psl.noaa.gov/thredds/dodsC/Datasets/godas/pottmp.{y}.nc")
s = ds.pottmp.isel(level=slice(0, 28), lat=slice(190, 255), lon=slice(129, 290)).load()
np.save(f"{raw}/godas_{y}.npy", s.values.astype("float32"))
if y == 1997: np.savez(f"{raw}/godas_axes.npz", lat=s.lat.values, lon=s.lon.values, level=s.level.values)
print(y, s.shape)
