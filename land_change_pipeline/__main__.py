"""Run the whole pipeline: python -m land_change_pipeline --config config.yaml"""

import argparse
import json
from pathlib import Path

import numpy as np
import xarray as xr
import yaml

from . import cartography, plots
from .processing import clear_mask, difference, mndwi, scale_reflectance, transition_areas_km2
from .search import load, open_catalog, pick_scene


def masked_mndwi(ds, t):
    """MNDWI for time slice t, NaN where qa_pixel flags fill/cloud/shadow."""
    green = scale_reflectance(ds.green.isel(time=t).values)
    swir1 = scale_reflectance(ds.swir16.isel(time=t).values)
    index = mndwi(green, swir1)
    index[~clear_mask(ds.qa_pixel.isel(time=t).values)] = np.nan
    return index


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="config.yaml")
    config_path = Path(parser.parse_args().config)
    cfg = yaml.safe_load(config_path.read_text())
    # Paths in the config are relative to the config file.
    cfg["map"]["locator"]["file"] = config_path.parent / cfg["map"]["locator"]["file"]
    out = config_path.parent / cfg["output_dir"]
    out.mkdir(parents=True, exist_ok=True)

    # 1. Choose scenes (pinned IDs win) and load both onto one 30 m grid.
    catalog = open_catalog()
    items = [pick_scene(catalog, cfg, period) for period in ("before", "after")]
    ds = load(items, cfg["crs"], cfg["resolution"], bbox=cfg["bbox"])
    # odc.stac sorts slices by time, so make sure index 0 really is the "before" scene.
    assert ds.time[0] < ds.time[1], "before scene must be older than after scene"
    dates = [it.datetime.date().isoformat() for it in items]
    platforms = [it.properties["platform"] for it in items]
    print(f"Before: {items[0].id}\nAfter:  {items[1].id}")

    # 2. Water index per date, then the difference.
    before, after = masked_mndwi(ds, 0), masked_mndwi(ds, 1)
    diff = difference(before, after)
    areas = transition_areas_km2(before, after, cfg["resolution"], cfg["water_threshold"])

    # 3. Outputs.
    da = xr.DataArray(diff, coords={"y": ds.y, "x": ds.x}, dims=("y", "x"),
                      attrs={"nodata": np.nan}).odc.assign_crs(cfg["crs"])
    da.odc.write_cog(out / "change.tif", overwrite=True)

    summary = {
        "name": cfg["name"],
        "bbox_wgs84": cfg["bbox"],
        "crs": cfg["crs"],
        "resolution_m": cfg["resolution"],
        "scenes": {
            period: {"id": it.id, "date": d, "platform": p, "cloud_cover_pct": it.properties["eo:cloud_cover"]}
            for period, it, d, p in zip(("before", "after"), items, dates, platforms)
        },
        "water_threshold_mndwi": cfg["water_threshold"],
        "water_fraction": {
            "before": round(float(np.nanmean(before > cfg["water_threshold"])), 4),
            "after": round(float(np.nanmean(after > cfg["water_threshold"])), 4),
        },
        **{k: round(v, 2) for k, v in areas.items()},
        "net_water_gain_km2": round(areas["land_to_water_km2"] - areas["water_to_land_km2"], 2),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))

    # 4. Maps. Context imagery covers a larger frame around the analysis area
    #    (display only; it is not part of any number above).
    left, right, bottom, top = cartography.frame_extent(plots.map_extent(ds))
    ctx = load(items, cfg["crs"], cfg["resolution"], x=(left, right), y=(bottom, top),
               bands=["red", "green", "blue"])
    plots.change_map(diff, ds, ctx, cfg, summary, out / "change_heatmap.png")
    plots.before_after(ds, ctx, cfg, summary, out / "before_after.png")


if __name__ == "__main__":
    main()
