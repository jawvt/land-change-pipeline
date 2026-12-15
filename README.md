# Land change pipeline

[![tests](../../actions/workflows/tests.yml/badge.svg)](../../actions/workflows/tests.yml)

Map where two images of the same place differ. **Read the [project report](docs/REPORT.md)** for the background and findings around Leeville, Louisiana.

There are two ways to use it:

1. **Compare two images you already have** (GeoTIFF, JPG, PNG, ...): one command gives you a change heatmap, a GeoTIFF you can open in QGIS, and a summary.
2. **The Leeville, Louisiana case study:** it downloads free Landsat imagery from 1990 and 2025 and maps where land became water.

## Compare your own images

Setup (once, needs Python 3.11):

```bash
make setup
```

Then point it at your two images, older one first:

```bash
python -m land_change_pipeline.compare before.tif after.tif
# or
make compare BEFORE=before.jpg AFTER=after.jpg
```

To try it straight away, `make compare` with no arguments uses the sample images in `examples/` (Leeville in 1990 and 2025).

![Change heatmap from the two example images](outputs/compare/change_heatmap.png)

It writes three files to `outputs/compare/` (change the folder with `--out`):

| File | What it is |
|---|---|
| `change_heatmap.png` | How much each pixel changed: dark = the same, bright = very different. The cyan line on the color bar is the cut-off for "changed". |
| `change.tif` | The same values as a GeoTIFF, for making your own maps in QGIS or ArcGIS. It has coordinates if your inputs did. |
| `summary.json` | Percent of the area that changed (and km² for georeferenced inputs), the threshold used, and any warnings. |

**Which images work**
- **GeoTIFFs with coordinates** (satellite or aerial downloads, exports from QGIS). The two images are lined up by their coordinates, even if they have different projections, resolutions or extents. Only the overlap is compared. This is the most reliable option.
- **Plain images** (JPG, PNG, screenshots). There are no coordinates, so the "after" image is resized to the "before" image. They must show **exactly the same view**, e.g. two screenshots taken at the same zoom and position. If the shapes differ, you'll get a warning.
- **Color or grayscale.** Color images compare red, green and blue. If either image has only one band, both are compared in gray.
- **Large images** are shrunk so the longest side is 4000 pixels (change with `--max-size`).

**How it works:** change vector analysis.
1. **Line up the two images** (by coordinates or by size).
2. **Stretch every band to a range of 0 to 1**, so an 8-bit photo and a 16-bit satellite image are comparable.
3. **Match the after image's overall brightness and contrast to the before image's.** A sunnier day or a hazier sky shouldn't count as change.
4. **Measure the change.** For each pixel, measure how far its color moved, giving roughly 0 (identical) to 1 (completely different).
5. **Split changed from unchanged.** Otsu's method picks the threshold automatically. Set your own with `--threshold 0.3`.

**Keep in mind:** this measures how different the images *look*, not what changed on the ground. Seasons, crops, tides, shadows from a different sun angle, clouds and changes in water color (sediment, algae) all count as change. Compare images from the same season and time of day where you can. In the Leeville example, the new LA-1 highway and the broken-up marsh stand out as expected, but so does muddier water in the bay. The Landsat case study below avoids that by measuring water with a water index instead of color.

## Leeville case study (Landsat)

This part of the pipeline downloads two Landsat images of the same place taken decades apart and maps where the ground got wetter or drier. The example is **Leeville, Louisiana**, at the southern end of Bayou Lafourche. Residents there describe land that has disappeared within their lifetimes, and Louisiana's coastal land loss from subsidence, storms, erosion and altered hydrology is well documented. It uses free Landsat Collection 2 data from Microsoft Planetary Computer (no account or API key needed). It computes a water index (MNDWI) for a 1990 scene and a 2025 scene and maps the difference. The Leeville run shows about **50 km² of land becoming water**, mostly in the marsh east and south-east of the bayou. This is set against about 4.5 km² of change the other way, much of it new roads and fill.

![MNDWI change heatmap, Leeville 1990 to 2025](outputs/change_heatmap.png)

![True-color before and after](outputs/before_after.png)

### Run it

Requires Python 3.11.

```bash
make setup          # creates .venv and installs pinned requirements
make run            # python -m land_change_pipeline --config config.yaml
make compare       # compare two images (defaults to the examples/)
make test           # unit tests, no network needed
```

A run takes under a minute (it streams only the small area of interest) and writes to `outputs/`:

| File | What it is |
|---|---|
| `change_heatmap.png` | Map sheet of ΔMNDWI (after − before). Teal = wetter, brown = drier, dark gray = no data |
| `before_after.png` | Map sheet of true-color images of both dates, for context |
| `change.tif` | The ΔMNDWI raster as a Cloud-Optimized GeoTIFF (UTM 15N), opens in QGIS. Not committed |
| `summary.json` | Scene IDs, dates, bounding box, water fractions and area estimates |

**Reproducibility:** the exact scene IDs are pinned in `config.yaml`, so reruns read the same pixels. To pick scenes again, set `scene_id: null`. The pipeline will then search the date window and choose the least-cloudy scene in the chosen months whose area of interest is at least 98% clear. Direct dependencies are pinned in `requirements.txt`.

**Another place:** copy `config.yaml` and change `bbox`, the date windows, the `crs` (the UTM zone for your area), the `labels` and the `map` section. For a new state's locator inset, run `python scripts/fetch_locator.py <state FIPS> <out.geojson>`. Then run with `--config your.yaml`.

### How it works

1. **Find the images.** Search the `landsat-c2-l2` collection for the bounding box. "Before" is a 1990 Landsat 5 scene. "After" is a 2022 to 2025 Landsat 8 or 9 scene. Both are taken from October to March so the season matches. Landsat 7 is excluded because of its scan-line gaps after 2003.
2. **Put both on the same grid.** Load the green, SWIR1, red, blue and `qa_pixel` bands at 30 m in UTM 15N. The grid matches Landsat's native pixel grid, so pixels line up without resampling.
3. **Convert to reflectance and remove bad pixels.** Apply the Collection 2 scale and offset (`DN × 0.0000275 − 0.2`). Mask any pixel that `qa_pixel` flags as fill, cloud, dilated cloud, cirrus or cloud shadow.
4. **Water index.** MNDWI = (green − SWIR1) / (green + SWIR1). Water reflects some green light but almost no shortwave infrared, so it scores above 0. Land and vegetation score below 0.
5. **Difference.** ΔMNDWI = after − before. Positive means wetter, which here usually means marsh broken up or replaced by open water.
6. **Area estimate.** Count pixels that went from MNDWI ≤ 0 to > 0 (land→water) and the reverse, × 900 m².

The scale/offset, band names and QA bit positions were checked against the live STAC metadata (`raster:bands` and `classification:bitfields`), not copied from memory. The pure functions are in [`processing.py`](land_change_pipeline/processing.py) and tested in [`tests/`](tests/).

### Map design

The two PNGs are laid out like a printed reference-map sheet, so they read on their own outside this README:

- **Featured area and context.** The analysis area is shown in full (heatmap or full color) with a dark outline. A frame around it shows the surrounding Landsat imagery, desaturated and lightened so it stays in the background. The context is for display only. No number comes from it.
- **Title block**, a **locator inset** (Louisiana parishes, with Lafourche in red and the map frame boxed), a **framed legend**, a **north arrow**, a **segmented scale bar** (0 to 5 miles) and a **credits block** (author, data sources, scene IDs, projection).
- **Alphanumeric reference grid** (A to H, 1 to 12) on the frame border. A **locator table** gives each labeled place's grid cell, and a **change table** gives the area totals in km² and mi².
- **Labels.** Towns are a dot with a serif label, and water bodies are blue italic. A label that would fall under the title, legend or other furniture is skipped on that sheet, so it appears only where there's room.
- **Color.** The heatmap uses ColorBrewer `BrBG`, a diverging ramp centered on 0 that is safe for color-blind readers. The range is fixed at ±1.0 (`map.change_limit`), not stretched to the data, so maps from different runs or places compare directly. No-data is a separate gray with its own legend entry.
- **Typography.** STIXGeneral, a Times-like serif that ships with matplotlib, so the sheets render the same on any machine.

### Limitations

- **Only two snapshots.** Water extent in a marsh changes with tide, wind-driven water levels, recent rain and season. A single day each in 1990 and 2025 can over- or under-state the long-term trend. Averaging several clear scenes per period would make the result more robust.
- **30 m pixels.** Narrow channels, small ponds and the edges of marsh fragments are blurred. Mixed pixels near the MNDWI = 0 threshold can flip class from small reflectance differences.
- **Different sensors.** Landsat 5 TM and Landsat 8 OLI have slightly different band responses. Level-2 surface reflectance reduces this but doesn't remove it.
- **Cloud mask false positives.** In the 2025 scene, the cloud mask flags the bright concrete of the elevated LA-1 highway near Leeville as cloud or shadow (about 0.4% of the area, shown gray).
- **The area figure is approximate.** It's a single-threshold pixel count, not a validated land-loss estimate. For authoritative numbers, see USGS coastal Louisiana land-area change studies.
- **MNDWI shows water, not causes.** The map shows *where* it got wetter, not *why*: subsidence, storms, canal dredging, erosion and sea-level rise all look the same.

## Data credits

- Landsat 5 TM and Landsat 8/9 OLI Collection 2 Level-2 data courtesy of the **U.S. Geological Survey**.
- Data access via the **Microsoft Planetary Computer** STAC API (`landsat-c2-l2`).
- Parish outlines for the locator inset: **U.S. Census Bureau** TIGERweb (public domain), saved in `land_change_pipeline/assets/` by `scripts/fetch_locator.py`.
- Place-label coordinates: © **OpenStreetMap** contributors (looked up with Nominatim and stored in `config.yaml`).

## Repo layout

```
config.yaml                    all settings (bbox, dates, pinned scenes, labels, map text)
land_change_pipeline/
  __main__.py                  entry point: runs the whole pipeline
  search.py                    STAC search, scene choice, loading onto one grid
  processing.py                pure functions: scaling, QA mask, MNDWI, difference, areas
  compare.py                   compare two images you already have
  plots.py                     the two map sheets (layout)
  cartography.py               map furniture: grid, inset, legend, tables, scale bars, labels
  assets/                      locator-inset outlines (GeoJSON)
scripts/fetch_locator.py       one-off download of the inset outlines
scripts/make_examples.py       writes the sample images in examples/
examples/                      Leeville 1990 and 2025 true-color GeoTIFFs to try compare on
tests/                         unit tests on tiny synthetic arrays and files
docs/REPORT.md                 the write-up: background, findings, limits
```

## License

MIT, see [LICENSE](LICENSE).
