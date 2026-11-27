"""Compliance & survey rules engine.

Setback analysis (structures too close to a parcel edge even when fully
inside), configurable topology rule packs (minimum area, single-part,
vertex budget) and ellipsoidal (pyproj.Geod) area cross-checks against the
UTM projection. All measurements are true metres/m².
"""

from typing import Any, Dict, List, Optional

import geopandas as gpd
import pandas as pd
from pyproj import Geod

from cadastre_core.services.geo import regularize, to_utm

# Statutory-style defaults (metres). Administrators may override per project.
DEFAULT_SETBACKS: Dict[str, float] = {
    "Residential": 1.5,
    "Agricultural": 3.0,
    "Commercial": 2.0,
    "Industrial": 5.0,
    "Government": 2.0,
    "Water body": 6.0,
}


def setback_analysis(
    parcels: gpd.GeoDataFrame,
    structures: gpd.GeoDataFrame,
    setbacks: Optional[Dict[str, float]] = None,
) -> gpd.GeoDataFrame:
    """Find structures violating land-use setbacks.

    A structure fully inside its parcel still violates when it encroaches the
    inner setback buffer. Returns one row per structure with the deepest
    violation (metres) and the governing land use.
    """
    cols = [
        "structure_id",
        "parcel_id",
        "survey_no",
        "owner",
        "land_use",
        "setback_m",
        "violation_m",
        "violation_area_m2",
        "status",
        "geometry",
    ]
    crs = parcels.crs if parcels is not None and getattr(parcels, "crs", None) is not None else "EPSG:4326"
    empty = gpd.GeoDataFrame({c: [] for c in cols}, geometry="geometry", crs=crs)
    if parcels is None or parcels.empty or structures is None or structures.empty:
        return empty

    rules = dict(DEFAULT_SETBACKS if setbacks is None else setbacks)
    p = regularize(parcels)
    s = regularize(structures)
    if p.empty or s.empty:
        return empty

    p_utm = to_utm(p)
    s_utm = to_utm(s)
    joined = gpd.sjoin(
        s_utm[["structure_id", "geometry"]].assign(_idx=range(len(s_utm))),
        p_utm[["parcel_id", "survey_no", "owner", "land_use", "geometry"]],
        how="inner",
        predicate="within",
    )
    rows: List[Dict[str, Any]] = []
    for _, row in joined.iterrows():
        land_use = str(row.get("land_use", "Residential"))
        setback = float(rules.get(land_use, 2.0))
        try:
            parcel_geom = p_utm.geometry.iloc[int(row["index_right"])]
            inner = parcel_geom.buffer(-setback)
            s_geom = s_utm.geometry.iloc[int(row["_idx"])]
            violation = s_geom.difference(inner).area if not inner.is_empty else s_geom.area
            depth = _violation_depth(s_geom, parcel_geom, setback)
        except Exception:
            continue
        rows.append(
            {
                "structure_id": str(row["structure_id"]),
                "parcel_id": str(row["parcel_id"]),
                "survey_no": str(row["survey_no"]),
                "owner": str(row.get("owner", "-")),
                "land_use": land_use,
                "setback_m": setback,
                "violation_m": round(depth, 3),
                "violation_area_m2": round(float(violation), 2),
                "status": "VIOLATION" if depth > 0.05 else "OK",
                "geometry": s.geometry.loc[s_utm.index[int(row["_idx"])]]
                if s.geometry.iloc[int(row["_idx"])] is not None
                else s_geom,
            }
        )
    if not rows:
        return empty
    out = gpd.GeoDataFrame(rows, geometry="geometry", crs=s.crs or crs)
    return out.sort_values("violation_m", ascending=False).reset_index(drop=True)


def _violation_depth(structure, parcel, setback: float) -> float:
    """Deepest penetration (m) into the setback corridor = setback − boundary distance."""
    try:
        gap = float(structure.distance(parcel.boundary))
        return max(0.0, setback - gap)
    except Exception:
        return 0.0


def validate_parcels(
    parcels: gpd.GeoDataFrame,
    min_area_m2: float = 50.0,
    allow_multipolygon: bool = False,
    max_vertices: int = 200,
) -> pd.DataFrame:
    """Configurable topology rule pack; returns one row per violation."""
    if parcels is None or parcels.empty:
        return pd.DataFrame(columns=["parcel_id", "survey_no", "rule", "detail", "value", "limit"])
    clean = regularize(parcels)
    utm = to_utm(clean)
    rows: List[Dict[str, Any]] = []
    for i, geom in enumerate(utm.geometry):
        pid = str(clean.iloc[i].get("parcel_id", f"P{i}"))
        sno = str(clean.iloc[i].get("survey_no", "-"))
        area = float(geom.area)
        if area < min_area_m2:
            rows.append({"parcel_id": pid, "survey_no": sno, "rule": "min_area", "detail": "parcel below statutory minimum", "value": round(area, 2), "limit": min_area_m2})
        if not allow_multipolygon and geom.geom_type not in ("Polygon",):
            rows.append({"parcel_id": pid, "survey_no": sno, "rule": "single_part", "detail": "multi-part parcel geometry", "value": geom.geom_type, "limit": "Polygon"})
        exterior = getattr(geom, "exterior", None)
        n_vertices = len(exterior.coords) - 1 if exterior is not None else 0
        if n_vertices > max_vertices:
            rows.append({"parcel_id": pid, "survey_no": sno, "rule": "vertex_budget", "detail": "over-densified boundary", "value": n_vertices, "limit": max_vertices})
    return pd.DataFrame(rows, columns=["parcel_id", "survey_no", "rule", "detail", "value", "limit"])


_GEOD = Geod(ellps="WGS84")


def geod_areas(parcels: gpd.GeoDataFrame) -> pd.DataFrame:
    """Ellipsoidal areas/perimeters on WGS84 — projection-independent truth."""
    if parcels is None or parcels.empty:
        return pd.DataFrame(columns=["parcel_id", "geod_area_m2", "geod_area_ha", "geod_perimeter_m"])
    clean = regularize(parcels)
    rows: List[Dict[str, Any]] = []
    for _, row in clean.iterrows():
        geom = row.geometry
        try:
            area, perim = _GEOD.geometry_area_perimeter(geom)
        except Exception:
            area, perim = 0.0, 0.0
        rows.append(
            {
                "parcel_id": str(row.get("parcel_id", "")),
                "geod_area_m2": round(abs(area), 2),
                "geod_area_ha": round(abs(area) / 10000.0, 4),
                "geod_perimeter_m": round(abs(perim), 2),
            }
        )
    return pd.DataFrame(rows)
