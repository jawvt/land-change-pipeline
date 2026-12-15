"""Pure array functions: no network, no files. Unit-tested in tests/test_processing.py.

Landsat Collection 2 Level-2 constants below were checked against the live
Planetary Computer STAC metadata (asset "raster:bands" and
"classification:bitfields" on landsat-c2-l2 items).
"""

import numpy as np

# Surface reflectance = DN * SCALE + OFFSET. DN 0 is nodata.
SR_SCALE = 2.75e-05
SR_OFFSET = -0.2
SR_NODATA = 0

# qa_pixel bits we treat as "bad": 0 fill, 1 dilated cloud, 2 cirrus
# (Landsat 8/9 only, always 0 on Landsat 5), 3 cloud, 4 cloud shadow.
QA_BAD_BITS = 0b11111


def scale_reflectance(dn):
    """Convert Level-2 surface reflectance DNs to reflectance (float32, NaN for nodata)."""
    dn = np.asarray(dn)
    sr = dn.astype("float32") * SR_SCALE + SR_OFFSET
    return np.where(dn == SR_NODATA, np.nan, sr).astype("float32")


def clear_mask(qa):
    """True where a pixel is not fill, cloud, dilated cloud, cirrus or cloud shadow."""
    return (np.asarray(qa).astype("uint16") & QA_BAD_BITS) == 0


def mndwi(green, swir1):
    """Modified Normalized Difference Water Index, (G - SWIR1) / (G + SWIR1).

    Water is usually > 0, land < 0. Clipped to [-1, 1] because small negative
    reflectances (allowed by the C2 offset) can push the ratio past the limits.
    """
    green = np.asarray(green, dtype="float32")
    swir1 = np.asarray(swir1, dtype="float32")
    denom = green + swir1
    with np.errstate(divide="ignore", invalid="ignore"):
        index = np.where(denom != 0, (green - swir1) / denom, np.nan)
    return np.clip(index, -1, 1).astype("float32")


def difference(before, after):
    """after - before. Positive = wetter (e.g. land turned to water)."""
    return (np.asarray(after) - np.asarray(before)).astype("float32")


def transition_areas_km2(before, after, pixel_size_m, threshold=0.0):
    """Area (km²) that changed class between dates, using MNDWI > threshold as water.

    Only pixels valid (non-NaN) on both dates count.
    Returns a dict with land_to_water_km2 and water_to_land_km2.
    """
    before = np.asarray(before)
    after = np.asarray(after)
    valid = np.isfinite(before) & np.isfinite(after)
    water_before = before > threshold
    water_after = after > threshold
    pixel_km2 = pixel_size_m**2 / 1e6
    return {
        "land_to_water_km2": float(np.sum(valid & ~water_before & water_after) * pixel_km2),
        "water_to_land_km2": float(np.sum(valid & water_before & ~water_after) * pixel_km2),
        "valid_area_km2": float(np.sum(valid) * pixel_km2),
    }
