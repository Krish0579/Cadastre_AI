"""Unit tests for Advanced Live Features:
1. Cryptographic Tampering Simulation & Self-Healing Audit
2. RTK Drone Photogrammetry Mission & Swath Simulator
"""

import os
import pytest
from shapely.geometry import Polygon
import geopandas as gpd

from cadastre_core.services.data import demo_parcels
from cadastre_core.services.docs import issue_deed
from cadastre_core.services import store
from cadastre_core.services.geo import simulate_drone_flight_mission


def test_cryptographic_tamper_simulation_and_restore(tmp_path, monkeypatch):
    # Use isolated test database
    db_file = str(tmp_path / "test_ledger.db")
    monkeypatch.setenv("CADASTREAI_DB", db_file)
    store.init_db()

    # 1. Issue and save a Genesis deed
    payload1 = {
        "parcel_id": "TN-CHN-VAD-180",
        "survey_no": "180",
        "village": "Vadapalani",
        "owner": "S. Priya",
        "area_ha": 0.05,
        "land_use": "Residential",
    }
    deed1 = issue_deed(payload1, prev_digest=None)
    store.save_deed(deed1["digest"], deed1["payload"], None, deed1["signature"])

    # 2. Issue and save a second chained deed
    payload2 = {
        "parcel_id": "TN-CHN-VAD-181",
        "survey_no": "181",
        "village": "Vadapalani",
        "owner": "R. Murugan",
        "area_ha": 0.06,
        "land_use": "Commercial",
    }
    deed2 = issue_deed(payload2, prev_digest=deed1["digest"])
    store.save_deed(deed2["digest"], deed2["payload"], deed1["digest"], deed2["signature"])

    # 3. Verify ledger is initially 100% intact
    status_before = store.chain_valid()
    assert status_before["deeds"] == 2
    assert status_before["intact"] is True

    # 4. Simulate unauthorized direct SQL tampering
    tampered = store.simulate_tamper_deed(digest_prefix=deed2["digest"][:12])
    assert tampered is not None

    # 5. Verify tampering is detected immediately (signature and payload mismatch)
    status_tampered = store.chain_valid()
    assert status_tampered["intact"] is False
    assert len(status_tampered["payload_mismatch"]) > 0 or len(status_tampered["signature_invalid"]) > 0

    # 6. Restore ledger integrity
    restored_cnt = store.restore_tampered_deeds()
    assert restored_cnt >= 1

    # 7. Check that the ledger heals and returns to 100% intact
    status_after = store.chain_valid()
    assert status_after["intact"] is True


def test_drone_flight_mission_simulator():
    parcels = demo_parcels()
    mission = simulate_drone_flight_mission(parcels, altitude_m=85.0, forward_overlap=0.80, side_overlap=0.70)

    assert mission != {}
    assert mission["flight_lines_count"] >= 2
    assert mission["total_photos"] >= 4
    assert mission["total_distance_km"] > 0
    assert mission["gsd_cm"] > 0
    assert 0.8 <= mission["gsd_cm"] <= 2.0  # ~1.25 cm/px

    lines_gdf = mission["lines_gdf"]
    triggers_gdf = mission["triggers_gdf"]
    swaths_gdf = mission["swaths_gdf"]

    assert not lines_gdf.empty
    assert not triggers_gdf.empty
    assert not swaths_gdf.empty
    assert len(triggers_gdf) == len(swaths_gdf)
