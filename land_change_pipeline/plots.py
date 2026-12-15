"""Figures: the change heatmap and a true-color before/after pair."""

import matplotlib

matplotlib.use("Agg")  # no display needed
import matplotlib.pyplot as plt
import numpy as np
from odc.geo.geom import point

from .processing import scale_reflectance

LABEL_BOX = dict(facecolor="white", alpha=0.75, edgecolor="none", pad=1.5)


def _map_extent(ds):
    """imshow extent (left, right, bottom, top) in projected metres, using pixel edges."""
    res = float(ds.x[1] - ds.x[0])
    return [float(ds.x[0]) - res / 2, float(ds.x[-1]) + res / 2,
            float(ds.y[-1]) - res / 2, float(ds.y[0]) + res / 2]


def _decorate(ax, ds, cfg, extent):
    """North arrow, scale bar and optional marker. Axes ticks hidden (coords in subtitle)."""
    ax.set_xticks([])
    ax.set_yticks([])
    # North arrow (projected grid is north-up)
    ax.annotate("N", xy=(0.95, 0.95), xytext=(0.95, 0.83), xycoords="axes fraction",
                ha="center", va="center", fontsize=11, fontweight="bold",
                arrowprops=dict(facecolor="black", width=3, headwidth=10))
    # 5 km scale bar in the lower left
    x0 = extent[0] + 0.05 * (extent[1] - extent[0])
    y0 = extent[2] + 0.05 * (extent[3] - extent[2])
    ax.plot([x0, x0 + 5000], [y0, y0], color="black", lw=4, solid_capstyle="butt")
    ax.text(x0 + 2500, y0 + 250, "5 km", ha="center", va="bottom", fontsize=9, bbox=LABEL_BOX)
    marker = cfg.get("marker")
    if marker:
        mx, my = point(marker["lon"], marker["lat"], "EPSG:4326").to_crs(cfg["crs"]).coords[0]
        ax.plot(mx, my, marker="o", ms=6, mfc="none", mec="black", mew=1.5)
        ax.text(mx + 300, my + 300, marker["name"], fontsize=9, fontweight="bold", bbox=LABEL_BOX)


def _extent_label(cfg):
    w, s, e, n = cfg["bbox"]
    return f"Extent {s:.2f}–{n:.2f}°N, {abs(e):.2f}–{abs(w):.2f}°W"


def change_heatmap(diff, ds, cfg, dates, path):
    extent = _map_extent(ds)
    # Symmetric colour limits centred on 0; the 99th percentile keeps outliers from washing it out.
    vmax = float(np.nanpercentile(np.abs(diff), 99))
    cmap = plt.get_cmap("BrBG").copy()
    cmap.set_bad("lightgrey")  # masked (cloud/shadow/fill) pixels

    fig, ax = plt.subplots(figsize=(8, 8.4))
    im = ax.imshow(diff, extent=extent, cmap=cmap, vmin=-vmax, vmax=vmax, interpolation="nearest")
    _decorate(ax, ds, cfg, extent)
    ax.set_title(f"Change in water index (MNDWI), {cfg['name']}\n{dates[0]} → {dates[1]}",
                 fontsize=13)
    ax.text(0.0, -0.02, f"{_extent_label(cfg)} · Landsat C2 L2, 30 m · grey = masked",
            transform=ax.transAxes, va="top", fontsize=8, color="dimgrey")
    cbar = fig.colorbar(im, ax=ax, orientation="horizontal", fraction=0.04, pad=0.06)
    cbar.set_label("ΔMNDWI (after − before)   ← drier / land gain      wetter / water gain →")
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def _rgb(ds, t):
    """Scaled reflectance RGB with a fixed stretch so both dates are comparable."""
    rgb = np.dstack([scale_reflectance(ds[b].isel(time=t).values) for b in ("red", "green", "blue")])
    rgb = np.clip(rgb / 0.2, 0, 1) ** (1 / 1.6)  # 0-20% reflectance stretch + mild gamma
    return np.nan_to_num(rgb, nan=1.0)  # nodata shown white


def before_after(ds, cfg, dates, platforms, path):
    extent = _map_extent(ds)
    fig, axes = plt.subplots(1, 2, figsize=(14, 7.4), layout="constrained")
    for t, ax in enumerate(axes):
        ax.imshow(_rgb(ds, t), extent=extent, interpolation="nearest")
        _decorate(ax, ds, cfg, extent)
        ax.set_title(f"{['Before', 'After'][t]}: {dates[t]} ({platforms[t]})", fontsize=12)
    fig.suptitle(f"True color, {cfg['name']}", fontsize=14)
    fig.supxlabel(_extent_label(cfg), fontsize=9, color="dimgrey")
    fig.savefig(path, dpi=130, bbox_inches="tight")
    plt.close(fig)
