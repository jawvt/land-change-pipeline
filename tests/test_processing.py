import numpy as np
import pytest

from land_change_pipeline.processing import (
    change_magnitude,
    clear_mask,
    difference,
    match_to,
    mndwi,
    otsu_threshold,
    scale_reflectance,
    stretch,
    transition_areas_km2,
)


def test_scale_reflectance_applies_scale_offset_and_nodata():
    dn = np.array([0, 7273, 43636], dtype="uint16")
    sr = scale_reflectance(dn)
    assert np.isnan(sr[0])  # DN 0 is nodata
    assert sr[1] == pytest.approx(0.0, abs=1e-4)  # 7273 * 2.75e-5 - 0.2 ~= 0
    assert sr[2] == pytest.approx(1.0, abs=1e-4)  # 43636 * 2.75e-5 - 0.2 ~= 1
    assert sr.dtype == np.float32


def test_clear_mask_flags_fill_cloud_shadow_cirrus():
    clear_water = (1 << 6) | (1 << 7)  # "clear" + "water" bits only
    qa = np.array(
        [
            1 << 6,  # clear land -> keep
            clear_water,  # clear water -> keep
            1 << 0,  # fill -> drop
            1 << 1,  # dilated cloud -> drop
            1 << 2,  # cirrus -> drop
            1 << 3,  # cloud -> drop
            1 << 4,  # cloud shadow -> drop
        ],
        dtype="uint16",
    )
    assert clear_mask(qa).tolist() == [True, True, False, False, False, False, False]


def test_mndwi_water_positive_land_negative():
    green = np.array([0.08, 0.05])
    swir1 = np.array([0.01, 0.25])
    index = mndwi(green, swir1)
    assert index[0] > 0  # water: bright green, dark SWIR
    assert index[1] < 0  # land/vegetation: SWIR brighter than green
    assert index[0] == pytest.approx((0.08 - 0.01) / 0.09)


def test_mndwi_handles_zero_denominator_and_clips():
    index = mndwi(np.array([0.0, 0.05]), np.array([0.0, -0.01]))
    assert np.isnan(index[0])
    assert index[1] == 1.0  # (0.06 / 0.04) = 1.5 clipped to 1


def test_difference_is_after_minus_before():
    before = np.array([-0.5, 0.3, np.nan])
    after = np.array([0.4, 0.3, 0.1])
    d = difference(before, after)
    assert d[0] == pytest.approx(0.9)  # got wetter
    assert d[1] == 0
    assert np.isnan(d[2])


def test_transition_areas_counts_only_valid_class_changes():
    before = np.array([-0.4, -0.4, 0.5, 0.5, np.nan])
    after = np.array([0.3, -0.2, -0.1, 0.6, 0.9])
    areas = transition_areas_km2(before, after, pixel_size_m=30)
    px = 30 * 30 / 1e6
    assert areas["land_to_water_km2"] == pytest.approx(1 * px)
    assert areas["water_to_land_km2"] == pytest.approx(1 * px)
    assert areas["valid_area_km2"] == pytest.approx(4 * px)


# --- Generic two-image comparison ---------------------------------------------


def test_stretch_maps_percentile_range_to_0_1():
    band = np.arange(101, dtype="float32").reshape(1, 1, 101)  # values 0..100
    valid = np.ones((1, 101), bool)
    out = stretch(band, valid)
    assert out.min() == 0 and out.max() == 1
    assert out[0, 0, 50] == pytest.approx(0.5, abs=0.01)


def test_match_to_equalises_mean_and_spread():
    rng = np.random.default_rng(0)
    ref = rng.normal(0.5, 0.1, (2, 20, 20))
    src = ref * 2 + 0.3  # same pattern, different exposure
    valid = np.ones((20, 20), bool)
    out = match_to(src, ref, valid)
    assert np.allclose(out, ref, atol=1e-5)  # exposure difference removed entirely


def test_change_magnitude_zero_when_identical_and_scaled_by_bands():
    before = np.zeros((3, 2, 2), "float32")
    assert change_magnitude(before, before).max() == 0
    after = before.copy()
    after[:, 0, 0] = 0.5  # every band moved by 0.5 at one pixel
    mag = change_magnitude(before, after)
    assert mag[0, 0] == pytest.approx(0.5)
    assert mag[1, 1] == 0


def test_otsu_threshold_splits_two_groups():
    rng = np.random.default_rng(1)
    low, high = rng.normal(0.1, 0.02, 900), rng.normal(0.6, 0.05, 100)
    t = otsu_threshold(np.concatenate([low, high, [np.nan]]))
    assert low.max() <= t < high.min()  # every pixel lands in its own group
