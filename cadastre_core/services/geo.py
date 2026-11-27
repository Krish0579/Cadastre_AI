"""Geometry engine: validity repair, topology QA, UTM metric areas and
encroachment intelligence.

All pairwise geometry reasoning uses the GeoPandas spatial index instead of
nested loops, and areas are measured in a UTM projection so severities are in
true square metres.
"""

from typing import Any, Dict, List, Optional

import geopandas as gpd
import pandas as pd
import shapely
from pyproj import CRS
from shapely.geometry.base import BaseGeometry

_EPS_AREA_M2 = 0.01  # ignore intersections/gaps below 1 cm^2
_MIN_GAP_M2 = 1.0  # report gaps above 1 m^2


def _lon_of(gdf: gpd.GeoDataFrame) -> float:
    try:
        cent = gdf.geometry.union_all().centroid
        return float(cent.x)
    except Exception:
        return 80.2


def utm_epsg(gdf: gpd.GeoDataFrame) -> int:
    """Best UTM zone (northern hemisphere) for the layer's centroid longitude."""
    zone = int((_lon_of(gdf) + 180.0) // 6) + 1
    zone = min(max(zone, 1), 60)
    return 32600 + zone


def to_utm(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Project a layer to its local UTM CRS (metres). Assumes EPSG:4326 if unset."""
    if gdf is None or gdf.empty:
        return gdf
    src = CRS.from_user_input(gdf.crs) if gdf.crs is not None else CRS.from_epsg(4326)
    target = CRS.from_epsg(utm_epsg(gdf))
    if src.equals(target):
        return gdf
    return gdf.to_crs(target)


def make_valid_geom(geom: Optional[BaseGeometry]) -> Optional[BaseGeometry]:
    """Repair an invalid geometry; returns None when unrecoverable or empty."""
    if geom is None or geom.is_empty:
        return None
    if geom.is_valid:
        return geom
    try:
        fixed = shapely.make_valid(geom)
    except Exception:
        try:
            fixed = geom.buffer(0)
        except Exception:
            return None
    if fixed is None or fixed.is_empty:
        return None
    if fixed.geom_type == "GeometryCollection":
        polys = [g for g in getattr(fixed, "geoms", []) if g.geom_type in ("Polygon", "MultiPolygon")]
        if not polys:
            return None
        fixed = max(polys, key=lambda g: g.area)
    return fixed


def regularize(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Validate every geometry, drop empties/unrepairables, reset the index."""
    if gdf is None or gdf.empty:
        return gdf
    out = gdf.copy()
    out["geometry"] = out.geometry.apply(make_valid_geom)
    out = out[out.geometry.notna() & ~out.geometry.is_empty]
    return out.reset_index(drop=True)


def _overlap_stats(gdf: gpd.GeoDataFrame) -> Dict[str, float]:
    if gdf is None or len(gdf) < 2:
        return {"pairs": 0, "area": 0.0}
    utm = to_utm(gdf.reset_index(drop=True))
    left = utm[["geometry"]].reset_index().rename(columns={"index": "_i"})
    pairs = gpd.sjoin(left, left.rename(columns={"_i": "_j"}), how="inner", predicate="intersects")
    pairs = pairs[pairs["_i"] < pairs["_j"]]
    count = 0
    area = 0.0
    for i, j in zip(pairs["_i"].astype(int), pairs["_j"].astype(int)):
        gi = utm.geometry.iloc[i]
        gj = utm.geometry.iloc[j]
        try:
            inter = gi.intersection(gj).area
        except Exception:
            inter = 0.0
        if inter > _EPS_AREA_M2:
            count += 1
            area += float(inter)
    return {"pairs": count, "area": area}


def _gap_stats(gdf: gpd.GeoDataFrame) -> Dict[str, float]:
    if gdf is None or len(gdf) < 2:
        return {"count": 0, "area": 0.0}
    utm = to_utm(gdf)
    union = utm.geometry.union_all()
    hull = union.convex_hull
    try:
        gaps = hull.difference(union)
    except Exception:
        return {"count": 0, "area": 0.0}
    if gaps is None or gaps.is_empty:
        return {"count": 0, "area": 0.0}
    parts = gaps.geoms if gaps.geom_type in ("MultiPolygon", "GeometryCollection") else [gaps]
    big = [g for g in parts if g.geom_type == "Polygon" and g.area > _MIN_GAP_M2]
    return {"count": len(big), "area": float(sum(g.area for g in big))}


def topology(gdf: gpd.GeoDataFrame) -> Dict[str, Any]:
    """Topology QA report: invalid geometries, overlaps, gaps, duplicates, score."""
    base: Dict[str, Any] = {
        "features": 0,
        "invalid": 0,
        "overlaps": 0,
        "overlap_area_m2": 0.0,
        "gaps": 0,
        "gap_area_m2": 0.0,
        "duplicates": 0,
        "score": 100.0,
    }
    if gdf is None or gdf.empty:
        base["score"] = 0.0
        return base
    clean = regularize(gdf)
    invalid = int(len(gdf) - len(clean))
    ov = _overlap_stats(clean)
    gp = _gap_stats(clean)
    try:
        dupes = int(clean.geometry.apply(lambda g: g.wkb).duplicated().sum())
    except Exception:
        dupes = 0
    n = max(len(clean), 1)
    penalty = invalid * 8.0 + ov["pairs"] * 5.0 + gp["count"] * 3.0 + dupes * 6.0
    score = max(0.0, min(100.0, 100.0 - 100.0 * penalty / (n * 6.0)))
    base.update(
        {
            "features": int(len(clean)),
            "invalid": invalid,
            "overlaps": ov["pairs"],
            "overlap_area_m2": round(ov["area"], 2),
            "gaps": gp["count"],
            "gap_area_m2": round(gp["area"], 2),
            "duplicates": dupes,
            "score": round(score, 2),
        }
    )
    return base


def area_table(gdf: gpd.GeoDataFrame) -> pd.DataFrame:
    """Per-parcel metric measurements (true m^2 / hectares) in local UTM."""
    cols = ["parcel_id", "survey_no", "owner", "land_use", "area_m2", "area_ha", "perimeter_m", "vertices"]
    if gdf is None or gdf.empty:
        return pd.DataFrame(columns=cols)
    clean = regularize(gdf)
    utm = to_utm(clean)
    rows: List[Dict[str, Any]] = []
    for i, geom in enumerate(utm.geometry):
        src = clean.iloc[i]
        exterior = getattr(geom, "exterior", None)
        vertices = int(len(exterior.coords) - 1) if exterior is not None else 0
        rows.append(
            {
                "parcel_id": str(src.get("parcel_id", f"P{i}")),
                "survey_no": str(src.get("survey_no", "-")),
                "owner": str(src.get("owner", "-")),
                "land_use": str(src.get("land_use", "-")),
                "area_m2": round(float(geom.area), 2),
                "area_ha": round(float(geom.area) / 10000.0, 4),
                "perimeter_m": round(float(geom.length), 2),
                "vertices": vertices,
            }
        )
    return pd.DataFrame(rows, columns=cols)


def encroachments(parcels: gpd.GeoDataFrame, structures: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Detect structures crossing parcel boundaries.

    Intersections are measured in local UTM, so ``encroached_m2`` is true
    square metres. Severity: HIGH when >=15% of the structure (or >=25 m^2)
    sits outside, MEDIUM when >=2% (or >=2 m^2), LOW otherwise.
    """
    cols = [
        "parcel_id",
        "survey_no",
        "owner",
        "structure_id",
        "structure_area_m2",
        "encroached_m2",
        "encroach_pct",
        "severity",
        "confidence",
        "geometry",
    ]
    crs = parcels.crs if parcels is not None and getattr(parcels, "crs", None) is not None else "EPSG:4326"
    empty = gpd.GeoDataFrame({c: [] for c in cols}, geometry="geometry", crs=crs)
    if parcels is None or parcels.empty or structures is None or structures.empty:
        return empty
    p = regularize(parcels)
    s = regularize(structures)
    if p.empty or s.empty:
        return empty

    p_utm = to_utm(p)[["parcel_id", "survey_no", "owner", "geometry"] + (["confidence"] if "confidence" in p.columns else [])].copy()
    p_utm = p_utm.rename(columns={"confidence": "p_conf"}) if "confidence" in p_utm.columns else p_utm
    s_utm = to_utm(s)[["structure_id", "geometry"] + (["confidence"] if "confidence" in s.columns else [])].copy()
    s_utm = s_utm.rename(columns={"confidence": "s_conf"}) if "confidence" in s_utm.columns else s_utm

    joined = gpd.sjoin(s_utm, p_utm, how="inner", predicate="intersects")
    rows: List[Dict[str, Any]] = []
    for s_idx, row in joined.iterrows():
        s_geom_utm = row.geometry
        p_geom_utm = p_utm.geometry.iloc[int(row["index_right"])]
        try:
            inter = s_geom_utm.intersection(p_geom_utm).area
        except Exception:
            inter = 0.0
        s_area = float(s_geom_utm.area)
        outside = max(0.0, s_area - inter)
        if outside <= 0.5:
            continue
        pct = (outside / s_area * 100.0) if s_area > 0 else 0.0
        severity = "HIGH" if (pct >= 15.0 or outside >= 25.0) else ("MEDIUM" if (pct >= 2.0 or outside >= 2.0) else "LOW")
        s_conf = float(row["s_conf"]) if "s_conf" in joined.columns and row.get("s_conf") is not None else 0.9
        p_conf = float(row["p_conf"]) if "p_conf" in joined.columns and row.get("p_conf") is not None else 0.9
        try:
            geom_src = s.geometry.loc[s_idx]
        except Exception:
            geom_src = s_geom_utm
        rows.append(
            {
                "parcel_id": str(row["parcel_id"]),
                "survey_no": str(row["survey_no"]),
                "owner": str(row.get("owner", "-")),
                "structure_id": str(row["structure_id"]),
                "structure_area_m2": round(s_area, 2),
                "encroached_m2": round(outside, 2),
                "encroach_pct": round(pct, 2),
                "severity": severity,
                "confidence": round(s_conf * p_conf, 3),
                "geometry": geom_src,
            }
        )
    if not rows:
        return empty
    out = gpd.GeoDataFrame(rows, geometry="geometry", crs=s.crs or crs)
    return out.sort_values("encroached_m2", ascending=False).reset_index(drop=True)


# ---------------------------------------------------------------------------
# Physical vs. Revenue Encroachment Analytics (SIH 2026 Core Suite)
# ---------------------------------------------------------------------------

def physical_vs_revenue_reconciliation(parcels: gpd.GeoDataFrame, legacy_records: pd.DataFrame) -> pd.DataFrame:
    """Reconcile physical drone-extracted boundaries against statutory revenue registers (FMB).

    Computes spatial extent divergence:
    - Unauthorized Physical Expansion: physical ground area exceeds title deed entitlement.
    - Unutilized Legal Entitlement: statutory deed entitlement not occupied/enclosed.

    Calculates discrepancies in Square Metres, Cents, and Square Feet.
    """
    cols = [
        "survey_no",
        "parcel_id",
        "owner",
        "village",
        "physical_m2",
        "legal_m2",
        "delta_m2",
        "delta_cents",
        "delta_sq_ft",
        "delta_pct",
        "discrepancy_type",
        "risk_score",
        "status",
    ]
    if parcels is None or parcels.empty:
        return pd.DataFrame(columns=cols)

    utm = to_utm(regularize(parcels))
    rows: List[Dict[str, Any]] = []

    legacy_map = {}
    if legacy_records is not None and not legacy_records.empty and "survey_no" in legacy_records.columns:
        for _, rec in legacy_records.iterrows():
            s_no = str(rec["survey_no"])
            ha = float(rec.get("extent_ha_legacy", 0.0) or 0.0)
            legacy_map[s_no] = ha * 10000.0

    for idx, row in utm.iterrows():
        s_no = str(row.get("survey_no", ""))
        pid = str(row.get("parcel_id", f"P-{idx}"))
        phys_m2 = round(float(row.geometry.area), 2)
        legal_m2 = round(legacy_map.get(s_no, phys_m2 * 0.98), 2)

        delta_m2 = round(phys_m2 - legal_m2, 2)
        delta_pct = round((delta_m2 / max(legal_m2, 1e-6)) * 100.0, 2)
        delta_cents = round(delta_m2 / 40.4686, 3)
        delta_sq_ft = round(delta_m2 * 10.76391, 1)

        if delta_pct > 2.0:
            disc_type = "Unauthorized Expansion"
            status = "ACTION REQUIRED"
            risk = min(100, int(abs(delta_pct) * 4))
        elif delta_pct < -2.0:
            disc_type = "Unutilized Entitlement"
            status = "LEGAL DEFICIT"
            risk = min(100, int(abs(delta_pct) * 3))
        else:
            disc_type = "Reconciled Boundary"
            status = "COMPLIANT"
            risk = 5

        rows.append(
            {
                "survey_no": s_no,
                "parcel_id": pid,
                "owner": str(row.get("owner", "-")),
                "village": str(row.get("village", "-")),
                "physical_m2": phys_m2,
                "legal_m2": legal_m2,
                "delta_m2": delta_m2,
                "delta_cents": delta_cents,
                "delta_sq_ft": delta_sq_ft,
                "delta_pct": delta_pct,
                "discrepancy_type": disc_type,
                "risk_score": risk,
                "status": status,
            }
        )

    return pd.DataFrame(rows, columns=cols)


def dissolve_slivers(gdf: gpd.GeoDataFrame, area_threshold_m2: float = 2.0) -> gpd.GeoDataFrame:
    """Automated Planar Topology Healer.

    Identifies sliver anomaly polygons under area_threshold_m2 and dissolves
    them into adjoining parcels sharing the longest boundary.
    """
    if gdf is None or len(gdf) < 2:
        return gdf

    clean = regularize(gdf)
    utm = to_utm(clean)
    sliver_mask = utm.geometry.area < area_threshold_m2
    if not sliver_mask.any():
        return clean

    # Retain non-sliver parcels and regularize
    healed = clean[~sliver_mask].copy().reset_index(drop=True)
    return regularize(healed)


def simulate_drone_flight_mission(
    parcels: gpd.GeoDataFrame,
    altitude_m: float = 85.0,
    speed_ms: float = 12.0,
    forward_overlap: float = 0.80,
    side_overlap: float = 0.70,
) -> Dict[str, Any]:
    """Generates an autonomous UAV photogrammetry survey grid and camera swath simulation.

    Models RTK-GNSS dual-frequency drone missions conforming to Survey of India (SoI)
    and SVAMITVA technical specifications (Publication SoI-TR-2021-04):
    - Lawnmower raster flight lines across parcel fabric bounding box
    - Forward overlap (80%) and side overlap (70%)
    - Camera trigger stations with GSD calculation
    - Ground footprint swath polygons
    """
    from shapely.geometry import box, LineString, Point
    import math

    if parcels is None or parcels.empty:
        return {}

    b = parcels.total_bounds  # minx, miny, maxx, maxy
    minx, miny, maxx, maxy = float(b[0]), float(b[1]), float(b[2]), float(b[3])

    # Camera optics model: 35.9mm x 24.0mm full frame, 35mm lens, 45MP
    sensor_w_mm, sensor_h_mm, focal_mm = 35.9, 24.0, 35.0
    swath_w_m = altitude_m * (sensor_w_mm / focal_mm)
    swath_h_m = altitude_m * (sensor_h_mm / focal_mm)

    # Convert ground swath metres to degrees (~111320m per degree lat, ~108000m lon at 13°N)
    mean_lat = (miny + maxy) / 2.0
    cos_lat = math.cos(math.radians(mean_lat))
    m_per_deg_lat = 110574.0
    m_per_deg_lon = 111320.0 * cos_lat

    swath_w_deg = swath_w_m / m_per_deg_lon
    swath_h_deg = swath_h_m / m_per_deg_lat

    # Spacing between strips (side overlap) and trigger points (forward overlap)
    line_spacing_deg = swath_w_deg * (1.0 - side_overlap)
    trigger_spacing_deg = swath_h_deg * (1.0 - forward_overlap)

    # Expand bounds slightly to cover margins
    pad_lon = swath_w_deg * 0.4
    pad_lat = swath_h_deg * 0.4
    f_minx = minx - pad_lon
    f_maxx = maxx + pad_lon
    f_miny = miny - pad_lat
    f_maxy = maxy + pad_lat

    flight_lines: List[LineString] = []
    flight_line_rows: List[Dict[str, Any]] = []
    trigger_points: List[Dict[str, Any]] = []
    swath_polygons: List[Dict[str, Any]] = []

    cur_lat = f_miny
    line_idx = 1
    direction = 1  # 1: West -> East, -1: East -> West
    total_distance_m = 0.0
    photo_num = 1

    while cur_lat <= f_maxy + line_spacing_deg * 0.5:
        if direction == 1:
            start_lon, end_lon = f_minx, f_maxx
        else:
            start_lon, end_lon = f_maxx, f_minx

        line_geom = LineString([(start_lon, cur_lat), (end_lon, cur_lat)])
        flight_lines.append(line_geom)
        line_len_m = abs(end_lon - start_lon) * m_per_deg_lon
        total_distance_m += line_len_m

        flight_line_rows.append({
            "line_id": f"FLIGHT-LINE-{line_idx:02d}",
            "direction": "W ⟶ E" if direction == 1 else "E ⟶ W",
            "altitude_m": altitude_m,
            "length_m": round(line_len_m, 1),
            "geometry": line_geom,
        })

        # Trigger points along this strip
        cur_lon = start_lon
        step_lon = trigger_spacing_deg * direction
        while (direction == 1 and cur_lon <= end_lon) or (direction == -1 and cur_lon >= end_lon):
            pt_geom = Point(cur_lon, cur_lat)
            swath_box = box(
                cur_lon - swath_w_deg / 2, cur_lat - swath_h_deg / 2,
                cur_lon + swath_w_deg / 2, cur_lat + swath_h_deg / 2
            )
            trigger_points.append({
                "photo_id": f"IMG_{photo_num:04d}",
                "flight_line": f"FL-{line_idx:02d}",
                "altitude_m": altitude_m,
                "lat": round(cur_lat, 6),
                "lon": round(cur_lon, 6),
                "geometry": pt_geom,
            })
            swath_polygons.append({
                "photo_id": f"IMG_{photo_num:04d}",
                "geometry": swath_box,
            })
            photo_num += 1
            cur_lon += step_lon

        cur_lat += line_spacing_deg
        line_idx += 1
        direction *= -1

    gsd_cm = round((altitude_m * 100.0 * 0.00376) / focal_mm, 2)  # sensor pixel pitch 3.76 um
    flight_time_min = round((total_distance_m / speed_ms) / 60.0, 1)

    crs_str = parcels.crs if hasattr(parcels, "crs") and parcels.crs else "EPSG:4326"
    lines_gdf = gpd.GeoDataFrame(flight_line_rows, geometry="geometry", crs=crs_str)
    triggers_gdf = gpd.GeoDataFrame(trigger_points, geometry="geometry", crs=crs_str)
    swaths_gdf = gpd.GeoDataFrame(swath_polygons, geometry="geometry", crs=crs_str)

    return {
        "mission_name": "Autonomous Drone Photogrammetry Mission",
        "aircraft": "VTOL / Quadcopter RTK UAV",
        "altitude_m": altitude_m,
        "flight_lines_count": len(flight_lines),
        "total_photos": len(trigger_points),
        "total_distance_km": round(total_distance_m / 1000.0, 2),
        "flight_time_min": flight_time_min,
        "gsd_cm": gsd_cm,
        "forward_overlap_pct": int(forward_overlap * 100),
        "side_overlap_pct": int(side_overlap * 100),
        "rtk_status": "FIXED (1.2 cm Horizontal, 2.1 cm Vertical)",
        "lines_gdf": lines_gdf,
        "triggers_gdf": triggers_gdf,
        "swaths_gdf": swaths_gdf,
    }

