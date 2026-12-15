"""Compare two images you already have and map where they differ.

    python -m land_change_pipeline.compare before.tif after.tif

Works with anything GDAL can read (GeoTIFF, JPG, PNG, ...). If both images are
georeferenced, the "after" image is aligned onto the "before" image's grid by
its coordinates. Otherwise it is resized to the same size, so the two images
must show the same view.

Method: change vector analysis. Each band is stretched to 0-1 and the "after"
image is matched to the "before" image's overall brightness and contrast, so
exposure or haze differences don't count as change. The heatmap is the
per-pixel distance between the two images' colours; Otsu's method picks the
threshold that splits pixels into "unchanged" and "changed".
"""

import argparse
import json
import warnings
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # no display needed
import matplotlib.pyplot as plt
import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.errors import NotGeoreferencedWarning
from rasterio.transform import Affine
from rasterio.warp import reproject

from .processing import change_magnitude, match_to, otsu_threshold, stretch

# Plain JPG/PNG files have no coordinates; that's expected, not a problem.
warnings.filterwarnings("ignore", category=NotGeoreferencedWarning)


def is_georeferenced(ds):
    return ds.crs is not None and not ds.transform.is_identity


def grid_for(ds, max_size):
    """Shape and transform for reading ds, shrunk so its longest side <= max_size."""
    scale = max(ds.height, ds.width) / max_size
    if scale <= 1:
        return (ds.height, ds.width), ds.transform
    shape = (max(1, round(ds.height / scale)), max(1, round(ds.width / scale)))
    return shape, ds.transform @ Affine.scale(ds.width / shape[1], ds.height / shape[0])


def read_bands(ds, nbands, shape):
    """Read the first three bands (or band 1) as float32 at `shape`, with NaN
    where the file has no data. If nbands == 1, a colour image is averaged to grey."""
    count = 3 if ds.count >= 3 else 1
    data = ds.read(list(range(1, count + 1)), out_shape=(count, *shape),
                   resampling=Resampling.bilinear).astype("float32")
    has_data = ds.dataset_mask(out_shape=shape, resampling=Resampling.nearest) > 0
    if nbands == 1 and count == 3:
        data = data.mean(axis=0, keepdims=True)
    data[:, ~has_data] = np.nan
    return data


def load_pair(before_path, after_path, max_size=4000):
    """Read both images onto the "before" image's grid.

    Returns (before, after, transform, crs, notes) where before/after are
    (bands, rows, cols) float arrays; transform/crs are None for plain images.
    """
    notes = []
    with rasterio.open(before_path) as b, rasterio.open(after_path) as a:
        nbands = 3 if (b.count >= 3 and a.count >= 3) else 1
        if nbands == 1 and max(b.count, a.count) >= 3:
            notes.append("One image has a single band, so both were compared in greyscale.")
        shape, transform = grid_for(b, max_size)
        if shape != (b.height, b.width):
            notes.append(f"Large image: compared at {shape[1]}x{shape[0]} pixels (--max-size).")
        before = read_bands(b, nbands, shape)

        if is_georeferenced(b) and is_georeferenced(a):
            a_shape, a_transform = grid_for(a, max_size)
            src = read_bands(a, nbands, a_shape)
            # Average when squeezing finer pixels into coarser ones, else interpolate.
            finer = a.crs == b.crs and abs(a_transform.a) < abs(transform.a)
            after = np.full_like(before, np.nan)
            reproject(src, after, src_transform=a_transform, src_crs=a.crs, src_nodata=np.nan,
                      dst_transform=transform, dst_crs=b.crs, dst_nodata=np.nan,
                      resampling=Resampling.average if finer else Resampling.bilinear)
            return before, after, transform, b.crs, notes

        if is_georeferenced(b) != is_georeferenced(a):
            notes.append("Only one image has coordinates, so they were matched by size, not location.")
        if abs(a.width / a.height - b.width / b.height) > 0.02 * (b.width / b.height):
            notes.append("The images have different shapes; the after image was stretched to fit. "
                         "Check they show the same view.")
        after = read_bands(a, nbands, shape)
        return before, after, None, None, notes


def analyse(before, after):
    """Change magnitude (NaN where either image lacks data), Otsu threshold and valid mask."""
    valid = np.isfinite(before).all(axis=0) & np.isfinite(after).all(axis=0)
    if not valid.any():
        raise SystemExit("The two images don't overlap (or have no valid pixels in common).")
    b = stretch(before, valid)
    a = match_to(stretch(after, valid), b, valid)
    magnitude = change_magnitude(b, a)
    magnitude[~valid] = np.nan
    return magnitude, otsu_threshold(magnitude), valid


def save_heatmap(magnitude, threshold, changed_pct, title, path):
    rows, cols = magnitude.shape
    vmax = float(np.nanpercentile(magnitude, 99.5)) or 1.0
    cmap = plt.get_cmap("magma").copy()
    cmap.set_bad("#cfcfcf")  # no data in one of the images
    fig, ax = plt.subplots(figsize=(9, 9 * rows / cols + 1.6), layout="constrained")
    im = ax.imshow(magnitude, cmap=cmap, vmin=0, vmax=vmax, interpolation="nearest")
    ax.set_axis_off()
    ax.set_title(f"{title}\n{changed_pct:.1f}% of the area changed (above the automatic threshold)",
                 fontsize=11)
    cbar = fig.colorbar(im, ax=ax, orientation="horizontal", fraction=0.05, pad=0.02)
    cbar.ax.axvline(threshold, color="cyan", lw=2)
    cbar.set_label("Amount of change (0 = identical). Cyan line = threshold for 'changed'")
    fig.savefig(path, dpi=150)
    plt.close(fig)


def save_geotiff(magnitude, transform, crs, path):
    profile = dict(driver="GTiff", dtype="float32", count=1, height=magnitude.shape[0],
                   width=magnitude.shape[1], nodata=np.nan, compress="deflate")
    if crs is not None:
        profile.update(crs=crs, transform=transform)
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(magnitude, 1)


def changed_area_km2(n_pixels, transform, crs):
    """Area of n pixels in km², only when the grid is in a projected CRS (metres/feet)."""
    if crs is None or not crs.is_projected:
        return None
    to_m = crs.linear_units_factor[1]
    return float(n_pixels * abs(transform.a * transform.e) * to_m**2 / 1e6)


def main():
    parser = argparse.ArgumentParser(description="Map where two images of the same place differ.")
    parser.add_argument("before", help="the older image (GeoTIFF, JPG, PNG, ...)")
    parser.add_argument("after", help="the newer image")
    parser.add_argument("--out", default="outputs/compare", help="output folder (default: outputs/compare)")
    parser.add_argument("--threshold", type=float, default=None,
                        help="change value above which a pixel counts as changed (default: automatic, Otsu)")
    parser.add_argument("--max-size", type=int, default=4000,
                        help="shrink images whose longest side exceeds this many pixels (default: 4000)")
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    before, after, transform, crs, notes = load_pair(args.before, args.after, args.max_size)
    magnitude, auto_threshold, valid = analyse(before, after)
    threshold = auto_threshold if args.threshold is None else args.threshold
    changed = valid & (magnitude > threshold)
    changed_pct = 100 * changed.sum() / valid.sum()

    names = f"{Path(args.before).name} → {Path(args.after).name}"
    save_heatmap(magnitude, threshold, changed_pct, names, out / "change_heatmap.png")
    save_geotiff(magnitude, transform, crs, out / "change.tif")
    summary = {
        "before": str(args.before),
        "after": str(args.after),
        "aligned_by": "coordinates" if crs is not None else "image size",
        "crs": crs.to_string() if crs is not None else None,
        "grid_rows_cols": list(magnitude.shape),
        "bands_compared": "RGB" if before.shape[0] == 3 else "single band",
        "method": "change vector analysis on stretched, brightness-matched bands",
        "threshold": round(threshold, 4),
        "threshold_source": "automatic (Otsu)" if args.threshold is None else "user",
        "changed_percent": round(float(changed_pct), 2),
        "changed_area_km2": None if (a := changed_area_km2(changed.sum(), transform, crs)) is None else round(a, 3),
        "pixels_compared_percent": round(100 * float(valid.mean()), 2),
        "notes": notes,
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")

    for note in notes:
        print("Note:", note)
    area = f" ({summary['changed_area_km2']} km²)" if summary["changed_area_km2"] is not None else ""
    print(f"{changed_pct:.1f}% of the compared area changed{area}.")
    print(f"Wrote {out / 'change_heatmap.png'}, {out / 'change.tif'} and {out / 'summary.json'}")


if __name__ == "__main__":
    main()
