"""Unit tests for FMB (Field Measurement Book) Ladder Diagram reconstruction."""

import pytest
from shapely.geometry import Polygon
from cadastre_core.services.cogo import compute_fmb_ladder
from cadastre_core.services.data import demo_parcels


def test_fmb_ladder_rectangle():
    # Simple 100m x 50m rectangle
    poly = Polygon([(0, 0), (100, 0), (100, 50), (0, 50), (0, 0)])
    ladder = compute_fmb_ladder(poly)

    assert ladder != {}
    assert "baseline_length_m" in ladder
    # Diagonal baseline across (0,0) to (100,50) = sqrt(100^2 + 50^2) = 111.80m
    assert 111.0 <= ladder["baseline_length_m"] <= 112.5
    assert ladder["station_count"] == 4
    assert len(ladder["ladder_records"]) == 4

    # Chainages must be ordered ascending
    chainages = [r["chainage_m"] for r in ladder["ladder_records"]]
    assert chainages == sorted(chainages)
    assert chainages[0] == 0.0
    assert abs(chainages[-1] - ladder["baseline_length_m"]) < 0.05


def test_fmb_ladder_demo_parcels():
    parcels = demo_parcels()
    first_poly = parcels.iloc[0].geometry
    ladder = compute_fmb_ladder(first_poly)

    assert ladder != {}
    assert ladder["baseline_length_m"] > 0
    assert ladder["station_count"] >= 4
    assert "schedule_df" in ladder
    assert not ladder["schedule_df"].empty
