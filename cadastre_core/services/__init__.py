"""Public surface of the cadastre_core service layer."""

from cadastre_core.services.cogo import (
    bowditch_adjust,
    bearing_between,
    closure_error,
    compute_fmb_ladder,
    destination,
    format_dms,
    polygon_from_points,
    shoelace_area,
    traverse,
)
from cadastre_core.services.geo import (
    area_table,
    encroachments,
    make_valid_geom,
    regularize,
    simulate_drone_flight_mission,
    to_utm,
    topology,
)
from cadastre_core.services.data import demo_legacy_records, demo_parcels, demo_structures
from cadastre_core.services.docs import (
    deed_pdf,
    deed_token,
    encroachment_csv,
    parcels_csv,
    parse_token,
    qr_png,
    verify_hash,
)
from cadastre_core.services.ai import change_detection, change_detection_epochs, detect_features, per_parcel_confidence
from cadastre_core.services.auth import authenticate, can, create_user, list_users, seed_demo_users, set_password
from cadastre_core.services.cogo import angular_misclosure, balance_bearings
from cadastre_core.services.rules import DEFAULT_SETBACKS, geod_areas, setback_analysis, validate_parcels
from cadastre_core.services.terrain import (
    colormap_png,
    hillshade,
    raster_metadata,
    raster_preview,
    slope_aspect,
    synthetic_dem,
    terrain_summary,
)

try:
    from cadastre_core.services.docs import issue_deed, sign_digest, verify_signature
except ImportError:  # pragma: no cover - cryptography optional
    issue_deed = None  # type: ignore[assignment]

__all__ = [
    "bowditch_adjust",
    "balance_bearings",
    "bearing_between",
    "closure_error",
    "compute_fmb_ladder",
    "destination",
    "format_dms",
    "angular_misclosure",
    "polygon_from_points",
    "shoelace_area",
    "traverse",
    "area_table",
    "encroachments",
    "make_valid_geom",
    "regularize",
    "to_utm",
    "topology",
    "demo_legacy_records",
    "demo_parcels",
    "demo_structures",
    "deed_pdf",
    "deed_token",
    "encroachment_csv",
    "issue_deed",
    "sign_digest",
    "verify_signature",
    "parcels_csv",
    "parse_token",
    "qr_png",
    "verify_hash",
    "change_detection",
    "change_detection_epochs",
    "detect_features",
    "per_parcel_confidence",
    "authenticate",
    "can",
    "create_user",
    "list_users",
    "seed_demo_users",
    "set_password",
    "DEFAULT_SETBACKS",
    "geod_areas",
    "setback_analysis",
    "validate_parcels",
    "colormap_png",
    "hillshade",
    "raster_metadata",
    "raster_preview",
    "slope_aspect",
    "synthetic_dem",
    "terrain_summary",
]
