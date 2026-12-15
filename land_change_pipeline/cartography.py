"""Print-map furniture modelled on a classic reference-map sheet.

Elements: serif title block, neatline with an alphanumeric reference grid,
locator inset, framed legend, locator tables keyed to grid cells, segmented
scale bars, north arrow, credits and muted context imagery around the
featured area. Nothing here reads satellite data; it only draws.
"""

import json
import string

import matplotlib.pyplot as plt
import numpy as np
from matplotlib import patheffects
from matplotlib.collections import PolyCollection
from matplotlib.patches import Polygon, Rectangle
from odc.geo.geom import point

# STIXGeneral (a Times-like serif) ships with matplotlib, so the look is the
# same on every machine, including CI. Hinting is off because haloed text is
# drawn as outlines: with hinting, measured and drawn widths differ and
# right-aligned lines (the credits) end up ragged.
plt.rcParams.update({"font.family": "STIXGeneral", "mathtext.fontset": "stix",
                     "text.hinting": "no_hinting", "text.hinting_factor": 1})

INK = "#1f1f1f"
GREY_TEXT = "#6e6e6e"
WATER_TEXT = "#2b6cb0"
TOWN = "#7a3b2e"
HIGHLIGHT = "#e06c6c"
GRID = "#7d7d7d"
HALO = [patheffects.withStroke(linewidth=3, foreground="white", alpha=0.85)]
METRES_PER_MILE = 1609.344


# --- Layout helpers -----------------------------------------------------------

def frame_extent(aoi_extent, top_band=0.22, bottom_band=0.24, side_pad=0.12):
    """Grow the analysis extent into a map frame.

    The extra space above and below holds the title and the legend, like the
    margins of a printed sheet, and shows the surroundings as muted context.
    Extents are (left, right, bottom, top) in projected metres.
    """
    left, right, bottom, top = aoi_extent
    width, height = right - left, top - bottom
    frame_h = height / (1 - top_band - bottom_band)
    return (left - side_pad * width, right + side_pad * width,
            bottom - bottom_band * frame_h, top + top_band * frame_h)


def axes_to_fig(ax, x0, y0, x1, y1):
    """Convert a box in axes fractions to a figure-fraction rect for add_axes."""
    pos = ax.get_position()
    return [pos.x0 + x0 * pos.width, pos.y0 + y0 * pos.height,
            (x1 - x0) * pos.width, (y1 - y0) * pos.height]


def mute(rgb, strength=0.7):
    """Desaturate and lighten imagery so it reads as background, not data."""
    grey = rgb.mean(axis=2, keepdims=True)
    return (0.35 * rgb + 0.65 * grey) * (1 - strength) + strength


def neatline(fig, axes, margin_in=0.32):
    """Outer border around one or more map frames, leaving room for grid labels."""
    w, h = fig.get_size_inches()
    x0 = min(a.get_position().x0 for a in axes) - margin_in / w
    y0 = min(a.get_position().y0 for a in axes) - margin_in / h
    x1 = max(a.get_position().x1 for a in axes) + margin_in / w
    y1 = max(a.get_position().y1 for a in axes) + margin_in / h
    fig.patches.append(Rectangle((x0, y0), x1 - x0, y1 - y0, transform=fig.transFigure,
                                 fill=False, edgecolor=INK, linewidth=1.4))


# --- Map frame ----------------------------------------------------------------

def reference_grid(ax, extent, ncols=8):
    """Draw a lettered/numbered grid and return locate(x, y) -> cell such as 'D5'."""
    left, right, bottom, top = extent
    cell_w = (right - left) / ncols
    nrows = max(1, round((top - bottom) / cell_w))
    cell_h = (top - bottom) / nrows
    for i in range(1, ncols):
        ax.axvline(left + i * cell_w, color=GRID, lw=0.5, alpha=0.6)
    for j in range(1, nrows):
        ax.axhline(top - j * cell_h, color=GRID, lw=0.5, alpha=0.6)
    letters = string.ascii_uppercase
    for i in range(ncols):
        xc = left + (i + 0.5) * cell_w
        for y, va in ((1.006, "bottom"), (-0.006, "top")):
            ax.text(xc, y, letters[i], transform=ax.get_xaxis_transform(),
                    ha="center", va=va, fontsize=9, color=INK)
    for j in range(nrows):
        yc = top - (j + 0.5) * cell_h
        for x, ha in ((-0.006, "right"), (1.006, "left")):
            ax.text(x, yc, str(j + 1), transform=ax.get_yaxis_transform(),
                    ha=ha, va="center", fontsize=9, color=INK)

    def locate(x, y):
        col = min(int((x - left) // cell_w), ncols - 1)
        row = min(int((top - y) // cell_h), nrows - 1)
        return f"{letters[col]}{row + 1}"

    return locate


def clean_frame(ax, extent):
    ax.set_xlim(extent[0], extent[1])
    ax.set_ylim(extent[2], extent[3])
    ax.set_xticks([])
    ax.set_yticks([])
    for spine in ax.spines.values():
        spine.set_linewidth(0.9)
        spine.set_color(INK)


def outline(ax, extent, **kw):
    """Outline of the featured (analysis) area."""
    left, right, bottom, top = extent
    ax.add_patch(Rectangle((left, bottom), right - left, top - bottom, fill=False,
                           edgecolor=kw.get("color", INK), linewidth=kw.get("lw", 1.3)))


def _label_box(ax, fx, fy, lab, size):
    """Rough box (axes fractions) a label will occupy, for collision checks."""
    width_pt = ax.bbox.width * 72 / ax.figure.dpi
    height_pt = ax.bbox.height * 72 / ax.figure.dpi
    w = len(lab["name"]) * size * 0.5 / width_pt
    h = size * 1.4 / height_pt
    if lab.get("kind", "town") != "town":
        return fx - w / 2, fy - h / 2, fx + w / 2, fy + h / 2
    if lab.get("side") == "left":
        return fx - w - 0.01, fy - h / 2, fx + 0.01, fy + h
    return fx - 0.01, fy - h / 2, fx + w + 0.01, fy + h


def place_labels(ax, labels, crs, extent, locate, size=11, avoid=()):
    """Draw towns (dot + label) and water names (blue italic). Returns locator rows.

    Labels outside the frame, or that would collide with furniture boxes in
    `avoid` (axes fractions x0, y0, x1, y1), are skipped.
    """
    rows = []
    for lab in labels:
        x, y = point(lab["lon"], lab["lat"], "EPSG:4326").to_crs(crs).coords[0]
        fx = (x - extent[0]) / (extent[1] - extent[0])
        fy = (y - extent[2]) / (extent[3] - extent[2])
        bx0, by0, bx1, by1 = _label_box(ax, fx, fy, lab, size)
        if bx0 < 0 or by0 < 0 or bx1 > 1 or by1 > 1:
            continue  # off the map
        if any(bx0 < a1 and bx1 > a0 and by0 < b1 and by1 > b0 for a0, b0, a1, b1 in avoid):
            continue  # would sit under the title, legend, etc.
        if lab.get("kind", "town") == "town":
            ax.plot(x, y, "o", ms=5.5, color=TOWN, mec="white", mew=0.9, zorder=5)
            left_side = lab.get("side") == "left"
            ax.annotate(lab["name"], (x, y), xytext=(-6 if left_side else 6, 4),
                        textcoords="offset points", ha="right" if left_side else "left",
                        fontsize=size + 2, color=INK, path_effects=HALO, zorder=6)
        else:
            ax.text(x, y, lab["name"], ha="center", va="center", fontsize=size,
                    style="italic", color=WATER_TEXT, rotation=lab.get("rotation", 0),
                    path_effects=HALO, zorder=6)
        rows.append([str(len(rows) + 1), lab["name"], locate(x, y)])
    return rows


# --- Furniture ----------------------------------------------------------------

def title_block(ax, title, place, subtitle, x=0.03, y=0.975, size=34):
    ax.text(x, y, title, transform=ax.transAxes, va="top", fontsize=size,
            fontweight="bold", color=INK, path_effects=HALO)
    ax.text(x, y - 0.045, place, transform=ax.transAxes, va="top", fontsize=size * 0.74,
            fontweight="bold", color=INK, path_effects=HALO)
    ax.text(x + 0.003, y - 0.083, subtitle, transform=ax.transAxes, va="top",
            fontsize=size * 0.4, color=INK, path_effects=HALO)


def locator_inset(fig, rect, geojson_path, name_field, highlight, frame_lonlat):
    """State outline with every county/parish, the highlighted one in red,
    and a black box for the map frame."""
    feats = json.loads(open(geojson_path).read())["features"]
    polys, colors = [], []
    for f in feats:
        geom = f["geometry"]
        parts = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
        for part in parts:
            polys.append(np.asarray(part[0]))
            colors.append(HIGHLIGHT if f["properties"][name_field] == highlight else "white")
    ax = fig.add_axes(rect)
    ax.add_collection(PolyCollection(polys, facecolors=colors, edgecolors=INK, linewidths=0.35))
    allpts = np.concatenate(polys)
    ax.set_xlim(allpts[:, 0].min(), allpts[:, 0].max())
    ax.set_ylim(allpts[:, 1].min(), allpts[:, 1].max())
    ax.set_aspect(1 / np.cos(np.radians(allpts[:, 1].mean())))  # simple lon/lat aspect fix
    w, s, e, n = frame_lonlat
    ax.add_patch(Rectangle((w, s), e - w, n - s, fill=False, edgecolor=INK, linewidth=1.2))
    ax.axis("off")
    return ax


def legend_panel(fig, rect, items, colorbar=None, title="Legend"):
    """Framed legend. items: list of (kind, label, style dict).

    kinds: 'patch' (filled box), 'outline' (empty box), 'dot', 'water' (text sample).
    colorbar: optional dict(cmap, vmin, vmax, ticks, label, left, right).
    """
    lax = fig.add_axes(rect)
    lax.set_xlim(0, 1)
    lax.set_ylim(0, 1)
    lax.axis("off")
    lax.add_patch(Rectangle((0, 0), 1, 1, facecolor="white", alpha=0.9, edgecolor=INK, lw=0.9))
    # Vertical layout is in inches (u = one inch in axes units) so text never
    # crowds, whatever the box height.
    u = 1 / (rect[3] * fig.get_size_inches()[1])
    lax.text(0.06, 1 - 0.12 * u, title, va="top", fontsize=14, fontweight="bold", color=INK)
    top = 1 - 0.45 * u
    if colorbar:
        cb = colorbar
        lax.text(0.06, top, cb["label"], va="top", fontsize=11.5, color=INK)
        cax = fig.add_axes([rect[0] + 0.06 * rect[2], rect[1] + (top - 0.5 * u) * rect[3],
                            0.88 * rect[2], 0.18 * u * rect[3]])
        grad = np.linspace(cb["vmin"], cb["vmax"], 256)[None, :]
        cax.imshow(grad, aspect="auto", cmap=cb["cmap"], vmin=cb["vmin"], vmax=cb["vmax"],
                   extent=[cb["vmin"], cb["vmax"], 0, 1])
        cax.set_yticks([])
        cax.set_xticks(cb["ticks"])
        cax.tick_params(labelsize=9.5, length=3, pad=1.5)
        for spine in cax.spines.values():
            spine.set_linewidth(0.6)
        lax.text(0.06, top - 0.78 * u, cb["left"], va="top", fontsize=9.5, color=GREY_TEXT)
        lax.text(0.94, top - 0.78 * u, cb["right"], va="top", ha="right", fontsize=9.5, color=GREY_TEXT)
        top -= 1.1 * u
    step = min(0.3 * u, (top - 0.08 * u) / max(len(items), 1))
    sym_h = 0.15 * u  # symbol box height
    for i, (kind, label, style) in enumerate(items):
        yc = top - (i + 0.5) * step
        if kind == "patch":
            lax.add_patch(Rectangle((0.06, yc - sym_h / 2), 0.09, sym_h, facecolor=style["color"],
                                    edgecolor=INK, lw=0.5))
        elif kind == "outline":
            lax.add_patch(Rectangle((0.06, yc - sym_h / 2), 0.09, sym_h, fill=False,
                                    edgecolor=style.get("color", INK), lw=1.3))
        elif kind == "dot":
            lax.plot(0.105, yc, "o", ms=5.5, color=TOWN, mec="white", mew=0.9)
        elif kind == "water":
            lax.text(0.105, yc, "Lake", ha="center", va="center", fontsize=10,
                     style="italic", color=WATER_TEXT)
        lax.text(0.2, yc, label, va="center", fontsize=12, color=INK)
    return lax


def table(fig, rect, col_labels, rows, col_widths, fontsize=10):
    """Small bordered locator/summary table, top-left aligned in rect."""
    tax = fig.add_axes(rect)
    tax.axis("off")
    tbl = tax.table(cellText=rows, colLabels=col_labels, colWidths=col_widths,
                    loc="upper left", cellLoc="left")
    tbl.auto_set_font_size(False)
    tbl.set_fontsize(fontsize)
    tbl.scale(1, 1.35)
    for (r, _), cell in tbl.get_celld().items():
        cell.set_edgecolor(INK)
        cell.set_linewidth(0.6)
        cell.set_facecolor("#f1f1ee" if r == 0 else "white")
        cell.set_alpha(0.92)
    return tax


def scale_bar(ax, x, y, frame_h, miles=5):
    """Alternating black/white segmented bar, one segment per mile, labelled
    0..miles above and "Miles" below. (x, y) is its lower-left in projected metres."""
    h = 0.006 * frame_h
    seg = METRES_PER_MILE
    for i in range(miles):
        ax.add_patch(Rectangle((x + i * seg, y), seg, h, facecolor=INK if i % 2 == 0 else "white",
                               edgecolor=INK, lw=0.8, zorder=7))
    for i in range(miles + 1):
        ax.text(x + i * seg, y + 1.4 * h, str(i), ha="center", va="bottom",
                fontsize=10.5, color=INK, path_effects=HALO, zorder=7)
    ax.text(x + miles * seg / 2, y - 0.8 * h, "Miles", ha="center", va="top",
            fontsize=11, color=INK, path_effects=HALO, zorder=7)


def north_arrow(ax, x, y, size=0.045):
    """Half-filled arrowhead with an N above; (x, y) is the arrow base in axes fractions."""
    w = size * 0.45
    tip = (x, y + size)
    ax.add_patch(Polygon([(x - w, y), tip, (x, y + 0.25 * size)], closed=True, transform=ax.transAxes,
                         facecolor=INK, edgecolor=INK, lw=0.8, zorder=7))
    ax.add_patch(Polygon([(x + w, y), tip, (x, y + 0.25 * size)], closed=True, transform=ax.transAxes,
                         facecolor="white", edgecolor=INK, lw=0.8, zorder=7))
    ax.text(x, y + size + 0.006, "N", transform=ax.transAxes, ha="center", va="bottom",
            fontsize=15, fontweight="bold", color=INK, path_effects=HALO, zorder=7)


def credits(ax, lines, x=0.985, y=0.012, fontsize=8.5):
    """Source/credit lines, each drawn separately and anchored at the same right
    edge (a single multi-line Text lets glyph metrics nudge line ends apart)."""
    line_h = fontsize * 1.3 / (ax.bbox.height * 72 / ax.figure.dpi)  # one line, in axes units
    for i, line in enumerate(reversed(lines)):
        ax.text(x, y + i * line_h, line, transform=ax.transAxes, ha="right", va="bottom",
                fontsize=fontsize, color=INK, path_effects=HALO, zorder=7)
