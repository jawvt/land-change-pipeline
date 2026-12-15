"""Alignment tests for the compare command, using tiny files written on the fly."""

import numpy as np
import rasterio
from rasterio.transform import from_origin

from land_change_pipeline.compare import analyse, load_pair


def scene(size, square):
    """Grey RGB scene with a bright square at (row0, row1, col0, col1) in fractions."""
    img = np.full((3, size, size), 60, dtype="uint8")
    r0, r1, c0, c1 = (int(f * size) for f in square)
    img[:, r0:r1, c0:c1] = 220
    return img


def write_geotiff(path, img, pixel_m):
    with rasterio.open(path, "w", driver="GTiff", dtype="uint8", count=3, height=img.shape[1],
                       width=img.shape[2], crs="EPSG:32615",
                       transform=from_origin(500000, 3300000, pixel_m, pixel_m)) as dst:
        dst.write(img)


def write_png(path, img):
    with rasterio.open(path, "w", driver="PNG", dtype="uint8", count=3,
                       height=img.shape[1], width=img.shape[2]) as dst:
        dst.write(img)


def test_georeferenced_pair_on_different_grids_aligns_by_coordinates(tmp_path):
    # Same 400 m x 400 m scene: "before" at 10 m pixels, "after" at 5 m pixels.
    write_geotiff(tmp_path / "b.tif", scene(40, (0.25, 0.5, 0.25, 0.5)), pixel_m=10)
    write_geotiff(tmp_path / "a.tif", scene(80, (0.25, 0.5, 0.25, 0.5)), pixel_m=5)
    before, after, transform, crs, _ = load_pair(tmp_path / "b.tif", tmp_path / "a.tif")
    assert before.shape == after.shape == (3, 40, 40)  # after resampled onto before's grid
    assert crs.to_epsg() == 32615
    magnitude, _, valid = analyse(before, after)
    assert valid.all()
    assert np.nanmax(magnitude) < 0.05  # nothing changed


def test_moved_square_shows_up_as_change(tmp_path):
    write_geotiff(tmp_path / "b.tif", scene(40, (0.1, 0.3, 0.1, 0.3)), pixel_m=10)
    write_geotiff(tmp_path / "a.tif", scene(40, (0.6, 0.8, 0.6, 0.8)), pixel_m=10)
    magnitude, threshold, _ = analyse(*load_pair(tmp_path / "b.tif", tmp_path / "a.tif")[:2])
    changed = magnitude > threshold
    assert changed[8, 8] and changed[28, 28]  # where the square left and where it arrived
    assert not changed[20, 2]  # background stayed the same


def test_plain_images_of_different_size_are_resized(tmp_path):
    write_png(tmp_path / "b.png", scene(40, (0.25, 0.5, 0.25, 0.5)))
    write_png(tmp_path / "a.png", scene(120, (0.25, 0.5, 0.25, 0.5)))
    before, after, transform, crs, notes = load_pair(tmp_path / "b.png", tmp_path / "a.png")
    assert transform is None and crs is None
    assert after.shape == before.shape == (3, 40, 40)
    assert notes == []  # same shape, so no warning
