"""The two map sheets: the change heatmap and the true-color before/after pair.

Layout follows a printed reference map: the analysis area is the featured
area, its surroundings are muted context, and the title, locator inset,
legend, tables, scale and credits sit in the frame's top and bottom bands.
Furniture positions are boxes in axes fractions (x0, y0, x1, y1); the same
boxes keep place labels from being drawn underneath them.
"""

from datetime import date

import matplotlib

matplotlib.use("Agg")  # no display needed
import matplotlib.pyplot as plt
import numpy as np
from odc.geo import CRS
from odc.geo.geom import box

from . import cartography as carto
from .processing import scale_reflectance

KM2_PER_MI2 = 2.589988
NO_DATA = "#8f8f8f"
SENSOR = {"landsat-5": "Landsat 5 TM", "landsat-8": "Landsat 8 OLI", "landsat-9": "Landsat 9 OLI-2"}

# Change map furniture (axes fractions of the single map frame).
CM_TITLE = (0.02, 0.86, 0.64, 0.99)
CM_INSET = (0.70, 0.795, 0.985, 0.985)
CM_LEGEND = (0.018, 0.045, 0.30, 0.228)
CM_PLACES = (0.315, 0.12, 0.53, 0.228)
CM_TOTALS = (0.315, 0.015, 0.53, 0.105)
CM_SCALE = (0.55, 0.0, 1.0, 0.23)  # north arrow, scale bars and credits

# Before/after furniture (axes fractions of each panel).
BA_YEAR = (0.02, 0.92, 0.17, 0.99)
BA_DATE = (0.02, 0.875, 0.42, 0.92)
BA_LEGEND = (0.025, 0.02, 0.43, 0.17)
BA_SCALE = (0.0, 0.0, 1.0, 0.23)  # right panel only


def map_extent(ds):
    """imshow extent (left, right, bottom, top) in projected metres, using pixel edges."""
    res = float(ds.x[1] - ds.x[0])
    return (float(ds.x[0]) - res / 2, float(ds.x[-1]) + res / 2,
            float(ds.y[-1]) - res / 2, float(ds.y[0]) + res / 2)


def true_color(ds, t):
    """RGB reflectance with a fixed 0-20% stretch so both dates are comparable."""
    rgb = np.dstack([scale_reflectance(ds[b].isel(time=t).values) for b in ("red", "green", "blue")])
    rgb = np.clip(rgb / 0.2, 0, 1) ** (1 / 1.6)
    return np.nan_to_num(rgb, nan=1.0)  # nodata shown white


def _long_date(iso):
    d = date.fromisoformat(iso)
    return f"{d.day} {d:%B %Y}"


def _frame_lonlat(frame, crs):
    bb = box(frame[0], frame[2], frame[1], frame[3], crs).to_crs("EPSG:4326").boundingbox
    return bb.left, bb.bottom, bb.right, bb.top


def _credits(cfg, scenes):
    m = cfg["map"]
    return [
        f"{m['author']} · {m['date']}",
        "Imagery: USGS Landsat Collection 2 Level-2, via Microsoft Planetary Computer",
        f"Scenes: {scenes['before']['id']}, {scenes['after']['id']}",
        "Boundaries: U.S. Census Bureau TIGERweb · Places: © OpenStreetMap contributors",
        f"Projection: {CRS(cfg['crs']).proj.name} ({cfg['crs']})",
    ]


def _inset(fig, rect, cfg, frame):
    loc = cfg["map"]["locator"]
    carto.locator_inset(fig, rect, loc["file"], loc["name_field"], loc["highlight"],
                        _frame_lonlat(frame, cfg["crs"]))


def _new_sheet(frame, map_w_in, margin_in=0.42, header_in=0.0, panels=1, gap_in=0.55):
    """Figure plus one or more map axes sized to the frame's aspect ratio."""
    map_h_in = map_w_in * (frame[3] - frame[2]) / (frame[1] - frame[0])
    fig_w = panels * map_w_in + (panels - 1) * gap_in + 2 * margin_in
    fig_h = map_h_in + header_in + 2 * margin_in
    fig = plt.figure(figsize=(fig_w, fig_h), facecolor="white")
    axes = [fig.add_axes([(margin_in + i * (map_w_in + gap_in)) / fig_w, margin_in / fig_h,
                          map_w_in / fig_w, map_h_in / fig_h]) for i in range(panels)]
    return fig, axes


def change_map(diff, aoi_ds, ctx, cfg, summary, path):
    """Main product: ΔMNDWI inside the analysis area over muted context imagery."""
    aoi, frame = map_extent(aoi_ds), map_extent(ctx)
    m, s = cfg["map"], summary["scenes"]
    limit = m["change_limit"]
    cmap = plt.get_cmap("BrBG").copy()  # colour-blind-safe diverging ramp, midpoint 0
    cmap.set_bad(NO_DATA)
    context = carto.mute(true_color(ctx, 1))

    fig, (ax,) = _new_sheet(frame, map_w_in=11)
    ax.imshow(context, extent=frame, interpolation="nearest")
    ax.imshow(diff, extent=aoi, cmap=cmap, vmin=-limit, vmax=limit, interpolation="nearest")
    carto.outline(ax, aoi)
    carto.clean_frame(ax, frame)
    locate = carto.reference_grid(ax, frame)
    places = carto.place_labels(ax, cfg.get("labels", []), cfg["crs"], frame, locate,
                                avoid=[CM_TITLE, CM_INSET, CM_LEGEND, CM_PLACES, CM_TOTALS, CM_SCALE])

    carto.title_block(ax, m["title"], f"{cfg['name']}, {s['before']['date'][:4]}–{s['after']['date'][:4]}",
                      f"Change in Landsat water index (ΔMNDWI), "
                      f"{_long_date(s['before']['date'])} to {_long_date(s['after']['date'])}")
    _inset(fig, carto.axes_to_fig(ax, *CM_INSET), cfg, frame)
    carto.legend_panel(
        fig, carto.axes_to_fig(ax, *CM_LEGEND),
        colorbar=dict(cmap=cmap, vmin=-limit, vmax=limit, ticks=[-limit, -limit / 2, 0, limit / 2, limit],
                      label="Water index change (after − before)",
                      left="Drier / land gain", right="Wetter / water gain"),
        items=[("outline", "Analysis area", {}),
               ("patch", "No data (cloud, shadow)", {"color": NO_DATA}),
               ("patch", f"Surroundings ({s['after']['date'][:4]} imagery)",
                {"color": np.median(context.reshape(-1, 3), axis=0)}),
               ("dot", "Towns", {}),
               ("water", "Water bodies", {})],
    )
    if places:
        carto.table(fig, carto.axes_to_fig(ax, *CM_PLACES), ["#", "Place", "Locator"], places,
                    [0.13, 0.6, 0.27])
    carto.table(fig, carto.axes_to_fig(ax, *CM_TOTALS), ["Change", "km²", "mi²"],
                [[name, f"{summary[key]:.1f}", f"{summary[key] / KM2_PER_MI2:.1f}"]
                 for name, key in (("Land → water", "land_to_water_km2"),
                                   ("Water → land", "water_to_land_km2"),
                                   ("Net water gain", "net_water_gain_km2"))],
                [0.56, 0.22, 0.22], fontsize=9.5)

    frame_w, frame_h = frame[1] - frame[0], frame[3] - frame[2]
    carto.north_arrow(ax, 0.79, 0.165)
    carto.scale_bars(ax, frame[0] + 0.62 * frame_w, frame[2] + 0.095 * frame_h, frame_h)
    carto.credits(ax, _credits(cfg, s))
    carto.neatline(fig, [ax])
    fig.savefig(path, dpi=150)
    plt.close(fig)


def before_after(aoi_ds, ctx, cfg, summary, path):
    """True-color pair: full colour inside the analysis area, muted outside."""
    aoi, frame = map_extent(aoi_ds), map_extent(ctx)
    s = summary["scenes"]
    header_in = 1.6
    fig, axes = _new_sheet(frame, map_w_in=7.6, header_in=header_in, panels=2)
    for t, (ax, period) in enumerate(zip(axes, ("before", "after"))):
        context = carto.mute(true_color(ctx, t))
        ax.imshow(context, extent=frame, interpolation="nearest")
        ax.imshow(true_color(aoi_ds, t), extent=aoi, interpolation="nearest")
        carto.outline(ax, aoi, color="white", lw=1.4)
        carto.clean_frame(ax, frame)
        locate = carto.reference_grid(ax, frame)
        avoid = [BA_YEAR, BA_DATE] + ([BA_LEGEND] if t == 0 else [BA_SCALE])
        carto.place_labels(ax, cfg.get("labels", []), cfg["crs"], frame, locate, size=10, avoid=avoid)
        ax.text(0.03, 0.975, s[period]["date"][:4], transform=ax.transAxes, va="top",
                fontsize=34, fontweight="bold", color=carto.INK, path_effects=carto.HALO)
        sensor = SENSOR.get(s[period]["platform"], s[period]["platform"])
        ax.text(0.035, 0.915, f"{_long_date(s[period]['date'])} · {sensor}", transform=ax.transAxes,
                va="top", fontsize=13, color=carto.INK, path_effects=carto.HALO)

    # Header band above both panels: title on the left, locator inset on the right.
    top, x0 = axes[0].get_position().y1, axes[0].get_position().x0
    fig_w, fig_h = fig.get_size_inches()
    years = f"{s['before']['date'][:4]} and {s['after']['date'][:4]}"
    fig.text(x0, top + 1.15 / fig_h, f"{cfg['name']}, {years}", fontsize=34, fontweight="bold",
             color=carto.INK, va="bottom")
    fig.text(x0 + 0.002, top + 0.7 / fig_h,
             "True-color Landsat imagery; the analysis area is in full color, its surroundings muted",
             fontsize=16, color=carto.INK, va="bottom")
    right = axes[1].get_position()
    _inset(fig, [right.x1 - 2.6 / fig_w, top + 0.25 / fig_h, 2.6 / fig_w, (header_in - 0.15) / fig_h],
           cfg, frame)

    carto.legend_panel(fig, carto.axes_to_fig(axes[0], *BA_LEGEND),
                       items=[("outline", "Analysis area (full color)", {"color": carto.INK}),
                              ("patch", "Surroundings (muted)", {"color": np.median(context.reshape(-1, 3), axis=0)}),
                              ("dot", "Towns", {}),
                              ("water", "Water bodies", {})])
    frame_w, frame_h = frame[1] - frame[0], frame[3] - frame[2]
    carto.north_arrow(axes[1], 0.13, 0.15)
    carto.scale_bars(axes[1], frame[0] + 0.25 * frame_w, frame[2] + 0.14 * frame_h, frame_h)
    carto.credits(axes[1], _credits(cfg, s))

    # Neatline around the whole sheet, header included.
    fig.patches.append(plt.Rectangle((0.1 / fig_w, 0.1 / fig_h), 1 - 0.2 / fig_w, 1 - 0.2 / fig_h,
                                     transform=fig.transFigure, fill=False, edgecolor=carto.INK, lw=1.4))
    fig.savefig(path, dpi=130)
    plt.close(fig)
