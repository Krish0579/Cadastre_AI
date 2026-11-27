"""Core regression tests. Runnable with pytest OR directly: python tests/test_core.py"""

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["CADASTREAI_DB"] = os.path.join(tempfile.mkdtemp(prefix="cadastre_test_"), "registry.db")

from cadastre_core.services import auth, rules, store  # noqa: E402
from cadastre_core.services.cogo import (
    angular_misclosure,
    bowditch_adjust,
    closure_error,
    format_dms,
    polygon_from_points,
    shoelace_area,
    traverse,
)
from cadastre_core.services.data import demo_legacy_records, demo_parcels, demo_structures
from cadastre_core.services.geo import (
    area_table,
    encroachments,
    make_valid_geom,
    regularize,
    topology,
    to_utm,
)
from cadastre_core.services.ai import (
    change_detection,
    change_detection_epochs,
    detect_features,
    per_parcel_confidence,
)
from cadastre_core.services.terrain import (
    colormap_png,
    hillshade,
    slope_aspect,
    synthetic_dem,
    terrain_summary,
)
from cadastre_core.services.docs import (
    deed_pdf,
    deed_token,
    encroachment_csv,
    issue_deed,
    parcels_csv,
    parse_token,
    qr_png,
    verify_hash,
    verify_signature,
)

from shapely.geometry import Polygon


def test_cogo_closed_rectangle():
    pts = traverse((0, 0), [{"bearing": 0, "length": 10}, {"bearing": 90, "length": 10}, {"bearing": 180, "length": 10}, {"bearing": 270, "length": 10}])
    assert closure_error(pts) < 1e-9
    assert polygon_from_points(pts) is not None
    assert abs(shoelace_area(pts[:-1])) - 100.0 < 1e-6


def test_bowditch_adjustment_converges():
    courses = [{"bearing": 0, "length": 30}, {"bearing": 90, "length": 40}, {"bearing": 180, "length": 30.4}, {"bearing": 269, "length": 39.6}]
    adj = bowditch_adjust((0, 0), courses)
    assert adj["closure_before"] > 0.5
    assert adj["closure_after"] < 1e-6
    assert 1180.0 < adj["area_m2"] < 1220.0
    assert len(adj["points"]) == 5


def test_format_dms():
    assert format_dms(90.5).startswith("90\u00b030'")


def test_demo_fabric_integrity():
    p = demo_parcels()
    assert len(p) == 20
    report = topology(p)
    assert report["invalid"] == 0
    assert report["overlaps"] == 0
    assert report["score"] > 90
    assert len(demo_legacy_records()) == 20


def test_encroachments_metric_and_severity():
    enc = encroachments(demo_parcels(), demo_structures())
    assert len(enc) >= 2
    assert set(enc["severity"]).issubset({"HIGH", "MEDIUM", "LOW"})
    assert (enc["encroached_m2"] > 0.5).all()
    assert (enc["encroach_pct"] > 0).all()
    assert (enc["severity"] == "HIGH").any()


def test_regularize_repairs_bowtie():
    bowtie = Polygon([(0, 0), (2, 2), (2, 0), (0, 2)])
    assert not bowtie.is_valid
    fixed = make_valid_geom(bowtie)
    assert fixed is not None and fixed.is_valid
    gdf = regularize(demo_parcels())
    assert (gdf.geometry.is_valid).all()


def test_area_table_utm():
    areas = area_table(demo_parcels())
    assert len(areas) == 20
    assert (areas["area_ha"] > 0.01).all()
    assert (areas["area_ha"] < 100).all()
    utm = to_utm(demo_parcels())
    assert utm.crs.to_epsg() == 32644  # Sulur, Coimbatore -> UTM 44N


def test_ai_detection_deterministic():
    p, s = demo_parcels(), demo_structures()
    det1, sum1 = detect_features(p, s)
    det2, sum2 = detect_features(p, s)
    assert len(det1) == len(det2)
    assert sum1["count"].tolist() == sum2["count"].tolist()
    conf = per_parcel_confidence(p)
    assert len(conf) == 20
    assert ((conf > 0.5) & (conf <= 0.995)).all()
    changes = change_detection(p)
    assert len(changes) == 20


def test_terrain_pipeline():
    dem = synthetic_dem((80.19, 13.04, 80.21, 13.06))
    slope, aspect = slope_aspect(dem["dem"], dem["transform"])
    hs = hillshade(dem["dem"], dem["transform"])
    assert slope.shape == dem["dem"].shape
    assert 0.0 <= hs.min() and hs.max() <= 1.0
    summary = terrain_summary(dem["dem"], slope)
    assert summary["relief_m"] >= 0
    png = colormap_png(dem["dem"], shade=hs, mode="elevation")
    assert png[:4] == b"\x89PNG"


def test_deed_hash_and_token_roundtrip():
    payload = {"parcel_id": "X", "survey_no": "1", "owner": "A"}
    digest = verify_hash(payload)
    assert digest == verify_hash(dict(reversed(list(payload.items()))))  # canonical, order-insensitive
    token = deed_token("X", digest, "2026-09-01T10:00:00+00:00")
    parsed = parse_token(token)
    assert parsed and parsed["parcel_id"] == "X" and parsed["digest_prefix"] == digest[:16].upper()
    assert parse_token("garbage") is None


def test_pdf_and_qr_bytes():
    payload = {"parcel_id": "X", "survey_no": "1", "owner": "A"}
    digest = verify_hash(payload)
    pdf_bytes = deed_pdf(payload, digest, "2026-09-01T10:00:00+00:00")
    assert pdf_bytes[:5] == b"%PDF-"
    assert qr_png("CADASTREAI|X|TEST|2026-09-01")[:8] == b"\x89PNG\r\n\x1a\n"


def test_csv_exports():
    assert b"parcel_id" in parcels_csv(demo_parcels())
    assert b"encroached_m2" in encroachment_csv(encroachments(demo_parcels(), demo_structures()))


def test_store_registry_and_chain():
    d1 = issue_deed({"parcel_id": "T1", "survey_no": "901", "owner": "X", "issued_utc": "2026-09-01T00:00:00+00:00"})
    store.save_deed(d1["digest"], d1["payload"], None, d1["signature"])
    d2 = issue_deed({"parcel_id": "T2", "survey_no": "902", "owner": "Y", "issued_utc": "2026-09-01T01:00:00+00:00"}, prev_digest=d1["digest"])
    store.save_deed(d2["digest"], d2["payload"], d1["digest"], d2["signature"])
    chain = store.chain_valid()
    assert chain["deeds"] >= 2 and chain["intact"]
    found = store.find_deed_by_prefix(d1["digest"][:16].upper())
    assert found and found["payload"]["parcel_id"] == "T1"
    store.replace_queue([{"case_id": "ENC-0001", "survey_no": "901", "issue": "test", "area_m2": 1.0, "priority": "HIGH", "status": "Awaiting officer"}])
    assert store.load_queue()[0]["case_id"] == "ENC-0001"
    store.append_audit("test", "detail")
    assert any(a["action"] == "test" for a in store.list_audit(limit=5))


def test_auth_rbac():
    user = auth.authenticate("officer", "Officer@123")
    assert user and user["role"] == "officer"
    assert auth.authenticate("officer", "wrong") is None
    assert auth.can("officer", "surveyor") and not auth.can("viewer", "officer")
    assert auth.can("admin", "admin") and not auth.can("surveyor", "officer")


def test_setback_and_rule_packs():
    report = rules.setback_analysis(demo_parcels(), demo_structures())
    assert len(report) > 0
    assert (report["status"] == "VIOLATION").any()  # BLDG-181-A sits 1.1 m off a 1.5 m corridor
    pack = rules.validate_parcels(demo_parcels(), min_area_m2=10**9)
    assert not pack.empty and (pack["rule"] == "min_area").all()


def test_geod_areas_track_utm():
    geod = rules.geod_areas(demo_parcels())
    from cadastre_core.services.geo import area_table

    merged = area_table(demo_parcels()).merge(geod, on="parcel_id")
    delta = (merged["geod_area_m2"] - merged["area_m2"]).abs() / merged["area_m2"]
    assert float(delta.max()) < 0.01  # within 1% at this longitude


def test_angular_misclosure():
    square = [{"bearing": 0, "length": 30}, {"bearing": 90, "length": 40}, {"bearing": 180, "length": 30}, {"bearing": 270, "length": 40}]
    am = angular_misclosure(square)
    assert am["required_deg"] == 360.0
    assert abs(am["misclosure_deg"]) < 1e-9
    assert abs(sum(am["turns_deg"]) - 360.0) < 1e-9


def test_epoch_change_detection():
    p = demo_parcels()
    report = change_detection_epochs(p, p.iloc[:5])
    assert len(report) == 20
    counts = report["event"].value_counts().to_dict()
    assert counts.get("New") == 15
    assert counts.get("Stable") == 5


def test_deed_signing():
    deed = issue_deed({"parcel_id": "S1", "survey_no": "910", "owner": "Z", "issued_utc": "2026-09-01T02:00:00+00:00"})
    assert deed["signature"] is not None
    assert verify_signature(deed["digest"], deed["signature"]) is True
    assert verify_signature("0" * 64, deed["signature"]) is False
    assert verify_signature(deed["digest"], None) is None


# ---------------------------------------------------------------------------
# SIH 2026 Core Suite Regression Tests
# ---------------------------------------------------------------------------

def test_cogo_douglas_peucker_and_orthogonal_snap():
    from cadastre_core.services.cogo import (
        cogo_regularize_polygon,
        douglas_peucker_simplify,
        orthogonal_snap_angles,
    )
    # Jittery 4-corner line with intermediate micro-noise points
    jittery_line = [(0.0, 0.0), (5.0, 0.02), (10.0, 0.0), (10.0, 5.02), (10.0, 10.0), (0.0, 10.0), (0.0, 0.0)]
    simplified = douglas_peucker_simplify(jittery_line, tolerance_m=0.1)
    assert len(simplified) < len(jittery_line)
    assert len(simplified) == 5  # 4 corners + closed loop

    # Jittery polygon
    noisy_poly = Polygon([(0.0, 0.0), (10.0, 0.1), (10.05, 10.0), (0.0, 10.05), (0.0, 0.0)])
    reg_poly = cogo_regularize_polygon(noisy_poly, dp_tolerance=0.2, snap_90=True)
    assert reg_poly.is_valid
    assert 95.0 < reg_poly.area < 105.0


def test_cogo_unit_conversions():
    from cadastre_core.services.cogo import convert_land_units
    units = convert_land_units(4046.86)
    assert abs(units["acres"] - 1.0) < 1e-3
    assert abs(units["cents"] - 100.0) < 0.1
    assert abs(units["sq_meters"] - 4046.86) < 1e-2
    assert units["sq_feet"] > 43_000.0


def test_3d_topographical_surface_metric_engine():
    from cadastre_core.services.terrain import compute_parcel_3d_metrics, synthetic_dem
    parcels = demo_parcels()
    dem = synthetic_dem(parcels.total_bounds, size=80)
    metrics = compute_parcel_3d_metrics(parcels, dem)
    assert len(metrics) == 20
    assert "surface_3d_m2" in metrics.columns
    assert "planar_m2" in metrics.columns
    assert "planar_cents" in metrics.columns
    assert "surface_3d_cents" in metrics.columns
    # True 3D topographical extent must always be >= 2D flat planar extent
    assert (metrics["surface_3d_m2"] >= metrics["planar_m2"]).all()
    assert (metrics["surface_3d_cents"] >= metrics["planar_cents"]).all()


def test_bhu_aadhaar_ulpin_generation():
    from cadastre_core.services.docs import generate_ulpin
    p = demo_parcels().iloc[0]
    ulpin = generate_ulpin(p.geometry, state_code="33", identifier=p["parcel_id"])
    assert len(ulpin) == 14
    assert ulpin.startswith("33")
    assert ulpin.isalnum()


def test_physical_vs_revenue_reconciliation():
    from cadastre_core.services.geo import physical_vs_revenue_reconciliation
    parcels = demo_parcels()
    legacy = demo_legacy_records()
    rec = physical_vs_revenue_reconciliation(parcels, legacy)
    assert len(rec) == len(parcels)
    assert "delta_m2" in rec.columns
    assert "delta_cents" in rec.columns
    assert "delta_sq_ft" in rec.columns
    assert "discrepancy_type" in rec.columns
    assert set(rec["discrepancy_type"]).issubset({"Unauthorized Expansion", "Unutilized Entitlement", "Reconciled Boundary"})


def test_encroachment_eviction_notice_pdf():
    from cadastre_core.services.docs import encroachment_notice_pdf
    enc = {
        "structure_id": "BLDG-181-B",
        "survey_no": "181",
        "encroached_m2": 14.25,
        "encroach_pct": 18.2,
        "severity": "HIGH",
    }
    parcel = {"survey_no": "181", "owner": "R. Murugan", "village": "Vadapalani"}
    pdf_bytes = encroachment_notice_pdf(enc, parcel)
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 2000


def test_3d_pydeck_layers_generation():
    from cadastre_core.services.terrain import build_3d_pydeck_layers
    from cadastre_core.services.data import demo_parcels, demo_structures
    parcels = demo_parcels()
    structures = demo_structures()
    layers, view_state = build_3d_pydeck_layers(parcels, structures)
    assert len(layers) == 2
    assert view_state.pitch == 52
    assert view_state.bearing == 32



if __name__ == "__main__":
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    failures = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"PASS {name}")
            except Exception as exc:  # noqa: BLE001
                failures += 1
                print(f"FAIL {name}: {exc}")
    sys.exit(1 if failures else 0)
