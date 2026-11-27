"""GeoAI detection engine (heuristic demo model).

A deterministic, dependency-free stand-in for a trained segmentation /
detection network. It derives per-parcel boundary confidence, building
detections, linear feature classes and change events from the vector layers
themselves, seeded by stable content hashes so results never drift between
reruns. Replace :func:`detect_features` internals with a real model service
while keeping the geospatial decision layer unchanged.
"""

from typing import Any, Dict, List, Tuple

import zlib

import geopandas as gpd
import pandas as pd
from shapely.geometry import LineString

from cadastre_core.services.geo import to_utm, regularize


def _seed_of(text: str) -> int:
    return zlib.crc32(text.encode("utf-8")) & 0xFFFFFFFF


def _rng(text: str) -> Any:
    import numpy as np

    return np.random.default_rng(_seed_of(text))


def per_parcel_confidence(parcels: gpd.GeoDataFrame, base: float = 0.90, spread: float = 0.07) -> pd.Series:
    """Deterministic boundary-extraction confidence per parcel (0..1)."""
    if parcels is None or parcels.empty:
        return pd.Series(dtype="float64")
    vals: List[float] = []
    for pid in parcels["parcel_id"].astype(str):
        r = _rng(f"boundary::{pid}")
        vals.append(round(min(0.995, max(0.55, base + float(r.uniform(-spread, spread)))), 3))
    return pd.Series(vals, index=parcels.index, dtype="float64")


def detect_features(
    parcels: gpd.GeoDataFrame, structures: gpd.GeoDataFrame, seed: str = "v1"
) -> Tuple[gpd.GeoDataFrame, pd.DataFrame]:
    """Run the heuristic extractor.

    Returns (detections GeoDataFrame, class summary DataFrame). Detections
    include buildings (from the structures layer), boundary traces and road /
    water classes sampled from the parcel mosaic.
    """
    if parcels is None or parcels.empty:
        det = gpd.GeoDataFrame(
            {
                "detection_id": [],
                "class": [],
                "confidence": [],
                "area_m2": [],
                "geometry": [],
            },
            geometry="geometry",
            crs="EPSG:4326",
        )
        return det, pd.DataFrame(columns=["class", "count", "mean_confidence"])

    p = regularize(parcels)
    rows: List[Dict[str, Any]] = []
    conf = per_parcel_confidence(p)

    for i, row in p.iterrows():
        rows.append(
            {
                "detection_id": f"BDY-{i:04d}",
                "class": "Parcel boundary",
                "confidence": float(conf.iloc[i]),
                "area_m2": 0.0,
                "geometry": row.geometry,
            }
        )

    if structures is not None and not structures.empty:
        s = regularize(structures)
        for sid, srow in s.iterrows():
            r = _rng(f"bldg::{srow.get('structure_id', sid)}::{seed}")
            c = float(srow.get("confidence", 0.9)) * float(r.uniform(0.97, 1.0))
            single = gpd.GeoDataFrame(
                [{"structure_id": str(srow.get("structure_id", sid)), "geometry": srow.geometry}],
                geometry="geometry",
                crs=s.crs,
            )
            utm = to_utm(single)
            rows.append(
                {
                    "detection_id": f"BLDG-{sid}",
                    "class": "Building",
                    "confidence": round(min(0.995, c), 3),
                    "area_m2": round(float(utm.geometry.iloc[0].area), 2),
                    "geometry": srow.geometry,
                }
            )

    union = to_utm(p).geometry.union_all()
    hull = union.convex_hull
    ring = list(hull.exterior.coords)
    step = max(1, len(ring) // 6)
    for k in range(0, len(ring) - 1, step):
        seg = ring[k : k + step + 1]
        if len(seg) < 2:
            continue
        r = _rng(f"road::{k}::{seed}")
        line = LineString(seg)
        rows.append(
            {
                "detection_id": f"ROAD-{k:04d}",
                "class": "Road / track",
                "confidence": round(float(r.uniform(0.84, 0.94)), 3),
                "area_m2": 0.0,
                "geometry": line,
            }
        )

    det = gpd.GeoDataFrame(rows, geometry="geometry", crs=p.crs or "EPSG:4326")
    summary = (
        det.drop(columns="geometry")
        .groupby("class")
        .agg(count=("detection_id", "size"), mean_confidence=("confidence", "mean"))
        .reset_index()
        .sort_values("count", ascending=False)
    )
    summary["mean_confidence"] = summary["mean_confidence"].round(3)
    return det, summary


def change_detection(parcels: gpd.GeoDataFrame, years: int = 5) -> pd.DataFrame:
    """Deterministic pseudo change events vs the previous survey cycle."""
    if parcels is None or parcels.empty:
        return pd.DataFrame(columns=["parcel_id", "survey_no", "area_ha", "prev_area_ha", "delta_pct", "event"])
    from cadastre_core.services.geo import area_table

    table = area_table(parcels)
    rows: List[Dict[str, Any]] = []
    for _, row in table.iterrows():
        r = _rng(f"change::{row['parcel_id']}")
        delta = float(r.uniform(-9.0, 9.0))
        prev = float(row["area_ha"]) / (1.0 + delta / 100.0)
        event = "Growth" if delta > 1.0 else ("Shrink" if delta < -1.0 else "Stable")
        rows.append(
            {
                "parcel_id": row["parcel_id"],
                "survey_no": row["survey_no"],
                "area_ha": float(row["area_ha"]),
                "prev_area_ha": round(prev, 4),
                "delta_pct": round(delta, 2),
                "event": event,
                "cycle_years": years,
            }
        )
    return pd.DataFrame(rows)


def change_detection_epochs(
    current: gpd.GeoDataFrame, previous: gpd.GeoDataFrame, threshold_pct: float = 1.0
) -> pd.DataFrame:
    """True epoch comparison: measured area change between two survey cycles.

    Parcels are matched on ``survey_no`` (fallback ``parcel_id``); areas are
    measured in the current layer's local UTM for both epochs. Rows with an
    unpaired counterpart are reported as New / Removed.
    """
    cols = ["survey_no", "parcel_id", "area_ha", "prev_area_ha", "delta_pct", "event"]
    from cadastre_core.services.geo import area_table

    if current is None or current.empty:
        return pd.DataFrame(columns=cols)
    curr = area_table(current)
    key = "survey_no" if "survey_no" in curr.columns else "parcel_id"
    prev = area_table(previous) if previous is not None and not previous.empty else pd.DataFrame(columns=curr.columns)
    prev_map = {str(k): row for k, row in prev.set_index(key).iterrows()} if not prev.empty else {}

    rows: List[Dict[str, Any]] = []
    for _, row in curr.iterrows():
        survey = str(row[key])
        prior = prev_map.pop(survey, None)
        area = float(row["area_ha"])
        if prior is None:
            rows.append({"survey_no": survey, "parcel_id": row["parcel_id"], "area_ha": area, "prev_area_ha": 0.0, "delta_pct": 100.0, "event": "New"})
            continue
        prev_area = float(prior["area_ha"])
        delta = (area - prev_area) / prev_area * 100.0 if prev_area > 0 else 0.0
        event = "Growth" if delta > threshold_pct else ("Shrink" if delta < -threshold_pct else "Stable")
        rows.append(
            {
                "survey_no": survey,
                "parcel_id": row["parcel_id"],
                "area_ha": round(area, 4),
                "prev_area_ha": round(prev_area, 4),
                "delta_pct": round(delta, 2),
                "event": event,
            }
        )
    for survey, prior in prev_map.items():
        rows.append({"survey_no": survey, "parcel_id": str(prior["parcel_id"]), "area_ha": 0.0, "prev_area_ha": float(prior["area_ha"]), "delta_pct": -100.0, "event": "Removed"})
    return pd.DataFrame(rows, columns=cols)
