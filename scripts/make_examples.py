"""Write the sample inputs in examples/: true-color GeoTIFFs of Leeville in
1990 and 2025, from the Landsat scenes pinned in config.yaml.

    python scripts/make_examples.py
"""

import sys
from pathlib import Path

import numpy as np
import rasterio
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from land_change_pipeline.plots import true_color  # noqa: E402
from land_change_pipeline.search import load, open_catalog  # noqa: E402

root = Path(__file__).resolve().parents[1]
cfg = yaml.safe_load((root / "config.yaml").read_text())
collection = open_catalog().get_collection("landsat-c2-l2")
items = [collection.get_item(cfg[period]["scene_id"]) for period in ("before", "after")]
ds = load(items, cfg["crs"], cfg["resolution"], bbox=cfg["bbox"], bands=["red", "green", "blue"])

for t, item in enumerate(items):
    rgb = (true_color(ds, t) * 255).round().astype("uint8").transpose(2, 0, 1)
    path = root / "examples" / f"leeville_{item.datetime.year}.tif"
    with rasterio.open(path, "w", driver="GTiff", dtype="uint8", count=3, height=rgb.shape[1],
                       width=rgb.shape[2], crs=cfg["crs"], transform=ds.odc.geobox.transform,
                       compress="deflate", photometric="RGB") as dst:
        dst.write(rgb)
        dst.update_tags(source=item.id)
    print(f"wrote {path} ({path.stat().st_size / 1e6:.1f} MB) from {item.id}")
