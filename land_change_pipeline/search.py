"""Find and load Landsat Collection 2 Level-2 scenes from Microsoft Planetary Computer."""

import numpy as np
import odc.stac
import planetary_computer
import pystac_client

from .processing import clear_mask

STAC_URL = "https://planetarycomputer.microsoft.com/api/stac/v1"
COLLECTION = "landsat-c2-l2"
# Asset names as listed in the landsat-c2-l2 collection's item_assets.
BANDS = ["blue", "green", "red", "swir16", "qa_pixel"]


def open_catalog():
    # sign_inplace adds short-lived read tokens to asset URLs; no account needed.
    return pystac_client.Client.open(STAC_URL, modifier=planetary_computer.sign_inplace)


def load(items, bbox, crs, resolution):
    """Load items onto one shared grid clipped to bbox (lon/lat, WGS84).

    anchor="center" puts pixel centres on multiples of the resolution, which is
    the native Landsat grid, so both dates line up without resampling.
    """
    return odc.stac.load(
        items,
        bands=BANDS,
        bbox=bbox,
        crs=crs,
        resolution=resolution,
        anchor="center",
        groupby="id",  # one time slice per scene
    )


def clear_fraction(item, bbox, crs, resolution):
    """Share of AOI pixels that are not fill/cloud/shadow in this scene's qa_pixel."""
    qa = odc.stac.load(
        [item], bands=["qa_pixel"], bbox=bbox, crs=crs, resolution=resolution, anchor="center"
    ).qa_pixel.values
    return float(clear_mask(qa).mean())


def pick_scene(catalog, cfg, period):
    """Return the scene to use for 'before' or 'after'.

    If a scene_id is pinned in the config, use it. Otherwise search the date
    window, keep the requested platforms and months, sort by scene cloud cover
    and return the first scene whose AOI is at least min_clear_fraction clear
    (which also rejects scenes that only partly cover the AOI).
    """
    p = cfg[period]
    if p.get("scene_id"):
        return catalog.get_collection(COLLECTION).get_item(p["scene_id"])

    items = catalog.search(
        collections=[COLLECTION],
        bbox=cfg["bbox"],
        datetime=p["datetime"],
        query={"eo:cloud_cover": {"lt": cfg["max_cloud_cover"]}, "platform": {"in": p["platforms"]}},
    ).item_collection()
    months = set(cfg["months"])
    candidates = sorted(
        (it for it in items if it.datetime.month in months),
        key=lambda it: it.properties["eo:cloud_cover"],
    )
    for item in candidates:
        frac = clear_fraction(item, cfg["bbox"], cfg["crs"], cfg["resolution"])
        print(f"  {period}: {item.id} cloud={item.properties['eo:cloud_cover']}% AOI clear={frac:.1%}")
        if frac >= cfg["min_clear_fraction"]:
            return item
    raise RuntimeError(f"No {period} scene meets the criteria; loosen the config.")


def true_color(ds, time_index):
    """Stack red/green/blue for one time slice as an (y, x, 3) uint16 array."""
    return np.dstack([ds[b].isel(time=time_index).values for b in ("red", "green", "blue")])
