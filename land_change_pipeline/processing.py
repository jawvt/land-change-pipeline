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


# --- Generic two-image comparison (any RGB or single-band imagery) ------------
# Arrays below are (bands, rows, cols) float arrays; `valid` is a (rows, cols)
# boolean mask of pixels that hold data in both images.


def stretch(bands, valid, low=2, high=98):
    """Scale each band to 0-1 using its own 2nd-98th percentile range.

    Puts images from different sources (8-bit photos, 16-bit satellite DNs,
    reflectance) on the same footing.
    """
    out = np.zeros(bands.shape, dtype="float32")
    for i, band in enumerate(bands):
        lo, hi = np.percentile(band[valid], [low, high])
        out[i] = np.clip((band - lo) / (hi - lo if hi > lo else 1.0), 0, 1)
    return out


def match_to(source, reference, valid):
    """Shift and scale each source band so its mean and spread match the reference.

    Removes whole-image differences (exposure, haze, sun angle) so that only
    local differences count as change.
    """
    out = np.zeros(source.shape, dtype="float32")
    for i in range(source.shape[0]):
        s, r = source[i][valid], reference[i][valid]
        out[i] = (source[i] - s.mean()) / (s.std() or 1.0) * r.std() + r.mean()
    return out


def change_magnitude(before, after):
    """Change vector analysis: per-pixel distance between the two images' band
    values, divided by sqrt(number of bands) so it stays on a ~0-1 scale."""
    return np.sqrt(((after - before) ** 2).sum(axis=0) / before.shape[0]).astype("float32")


def otsu_threshold(values, bins=256):
    """Otsu's automatic threshold: the cut that best separates the values into
    two groups (here: 'unchanged' and 'changed'). NaNs are ignored."""
    v = np.asarray(values)
    v = v[np.isfinite(v)]
    hist, edges = np.histogram(v, bins=bins)
    centers = (edges[:-1] + edges[1:]) / 2
    w0 = np.cumsum(hist)  # pixels at or below each cut
    w1 = w0[-1] - w0  # pixels above it
    m0 = np.cumsum(hist * centers)
    mean0 = m0 / np.where(w0 == 0, 1, w0)
    mean1 = (m0[-1] - m0) / np.where(w1 == 0, 1, w1)
    between_class_variance = w0 * w1 * (mean0 - mean1) ** 2
    return float(edges[1:][np.argmax(between_class_variance)])
