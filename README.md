# Land change pipeline

[![tests](../../actions/workflows/tests.yml/badge.svg)](../../actions/workflows/tests.yml)

A small, reproducible pipeline that compares two Landsat images of the same place taken decades apart and maps where the ground got wetter or drier. The example case is **Leeville, Louisiana**, at the southern end of Bayou Lafourche. Residents there describe land that has disappeared within their lifetimes, and Louisiana's coastal land loss from subsidence, storms, erosion and altered hydrology is well documented. The pipeline uses free Landsat Collection 2 data from Microsoft Planetary Computer (no account or API key needed). It computes a water index (MNDWI) for a 1990 scene and a 2025 scene, and outputs a heatmap of the difference. For the Leeville run, it shows about **50 km² of land becoming water**, mostly in the marsh east and south-east of the bayou. This is set against about 4.5 km² of change the other way, much of it new roads and fill.

![MNDWI change heatmap, Leeville 1990 to 2025](outputs/change_heatmap.png)

![True-color before and after](outputs/before_after.png)

## Run it

Requires Python 3.11.

```bash
make setup          # creates .venv and installs pinned requirements
make run            # python -m land_change_pipeline --config config.yaml
make test           # unit tests, no network needed
```

A run takes under a minute (it streams only the small area of interest) and writes to `outputs/`:

| File | What it is |
|---|---|
| `change_heatmap.png` | ΔMNDWI (after − before). Teal = wetter, brown = drier, grey = masked |
| `before_after.png` | True-color images of both dates for context |
| `change.tif` | The ΔMNDWI raster as a Cloud-Optimized GeoTIFF (UTM 15N), opens in QGIS. Not committed |
| `summary.json` | Scene IDs, dates, bounding box, water fractions and area estimates |

**Reproducibility:** the exact scene IDs are pinned in `config.yaml`, so reruns read the same pixels. To pick scenes again, set `scene_id: null`. The pipeline will then search the date window and choose the least-cloudy scene in the chosen months whose area of interest is at least 98% clear. Direct dependencies are pinned in `requirements.txt`.

**Another place:** copy `config.yaml`, change `bbox`, `marker`, the date windows and the `crs` (the UTM zone for your area), and run with `--config your.yaml`.

## How it works

1. **Find the images.** Search the `landsat-c2-l2` collection for the bounding box. "Before" is a 1990 Landsat 5 scene; "after" is a 2022–2025 Landsat 8 or 9 scene. Both are taken from October–March so the season matches. Landsat 7 is excluded because of its scan-line gaps after 2003.
2. **Put both on the same grid.** Load the green, SWIR1, red, blue and `qa_pixel` bands at 30 m in UTM 15N. The grid matches Landsat's native pixel grid, so pixels line up without resampling.
3. **Convert to reflectance and remove bad pixels.** Apply the Collection 2 scale and offset (`DN × 0.0000275 − 0.2`). Mask any pixel that `qa_pixel` flags as fill, cloud, dilated cloud, cirrus or cloud shadow.
4. **Water index.** MNDWI = (green − SWIR1) / (green + SWIR1). Water reflects some green light but almost no shortwave infrared, so it scores above 0. Land and vegetation score below 0.
5. **Difference.** ΔMNDWI = after − before. Positive means wetter, which here usually means marsh broken up or replaced by open water.
6. **Area estimate.** Count pixels that went from MNDWI ≤ 0 to > 0 (land→water) and the reverse, × 900 m².

The scale/offset, band names and QA bit positions were checked against the live STAC metadata (`raster:bands` and `classification:bitfields`), not copied from memory. The pure functions are in [`processing.py`](land_change_pipeline/processing.py) and tested in [`tests/`](tests/).

## Limitations

- **Only two snapshots.** Water extent in a marsh changes with tide, wind-driven water levels, recent rain and season. A single day each in 1990 and 2025 can over- or under-state the long-term trend. Averaging several clear scenes per period would make the result more robust.
- **30 m pixels.** Narrow channels, small ponds and the edges of marsh fragments are blurred. Mixed pixels near the MNDWI = 0 threshold can flip class from small reflectance differences.
- **Different sensors.** Landsat 5 TM and Landsat 8 OLI have slightly different band responses. Level-2 surface reflectance reduces this but doesn't remove it.
- **Cloud mask false positives.** In the 2025 scene, the cloud mask flags the bright concrete of the elevated LA‑1 highway near Leeville as cloud or shadow (about 0.4% of the area, shown grey).
- **The area figure is approximate.** It's a single-threshold pixel count, not a validated land-loss estimate. For authoritative numbers, see USGS coastal Louisiana land-area change studies.
- **MNDWI shows water, not causes.** The map shows *where* it got wetter, not *why*: subsidence, storms, canal dredging, erosion and sea-level rise all look the same.

## Data credits

- Landsat 5 TM and Landsat 8/9 OLI Collection 2 Level-2 data courtesy of the **U.S. Geological Survey**.
- Data access via the **Microsoft Planetary Computer** STAC API (`landsat-c2-l2`).

## Repo layout

```
config.yaml                    all settings (bbox, dates, pinned scenes, thresholds)
land_change_pipeline/
  __main__.py                  entry point: runs the whole pipeline
  search.py                    STAC search, scene choice, loading onto one grid
  processing.py                pure functions: scaling, QA mask, MNDWI, difference, areas
  plots.py                     heatmap and before/after figures
tests/test_processing.py       unit tests on tiny synthetic arrays
docs/MOTIVATION.md             why this project exists
```

## License

MIT, see [LICENSE](LICENSE).
