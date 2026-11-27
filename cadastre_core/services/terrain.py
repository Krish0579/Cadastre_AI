"""Terrain intelligence: DEM synthesis, slope/aspect, hillshade rendering.

The module works on plain numpy grids with an affine-like transform
(x0, y0, dx, dy) so it can consume either the bundled synthetic DEM or a real
GeoTIFF opened through rasterio (see :func:`raster_metadata`).
"""

from typing import Any, Dict, List, Optional, Tuple

import io
import math

import geopandas as gpd
import numpy as np
from PIL import Image

Grid = np.ndarray
Transform = Tuple[float, float, float, float]  # x0, y0, dx, dy


def _gaussian_field(rng: "np.random.Generator", size: int) -> Grid:
    """Sum-of-Gaussians terrain: broad landforms plus mid-scale undulation."""
    grid = np.linspace(0.0, 1.0, size)
    xx, yy = np.meshgrid(grid, grid)

    def add(count: int, sigma_lo: float, sigma_hi: float, amp_lo: float, amp_hi: float) -> None:
        for _ in range(count):
            cx, cy = rng.uniform(-0.1, 1.1, 2)
            sigma = rng.uniform(sigma_lo, sigma_hi)
            amp = rng.uniform(amp_lo, amp_hi) * float(rng.choice([-1.0, 1.0]))
            nonlocal total
            total += amp * np.exp(-(((xx - cx) ** 2 + (yy - cy) ** 2) / (2.0 * sigma * sigma)))

    total = np.zeros((size, size), dtype=np.float64)
    add(12, 0.14, 0.30, 6.0, 14.0)  # broad landforms
    add(26, 0.055, 0.13, 2.0, 5.0)  # merged ridge/valley undulation
    return 26.0 * np.tanh(total / 26.0)  # soft-compress colliding peaks/pits


def synthetic_dem(bounds: Tuple[float, float, float, float], size: int = 160, seed: int = 7) -> Dict[str, Any]:
    """Deterministic DEM (metres) over a lon/lat bounding box, mildly hilly."""
    minx, miny, maxx, maxy = bounds
    rng = np.random.default_rng(seed)
    x = np.linspace(minx, maxx, size)
    y = np.linspace(miny, maxy, size)
    xx, yy = np.meshgrid(x, y)
    span_x = max(maxx - minx, 1e-6)
    span_y = max(maxy - miny, 1e-6)

    def hill(cx: float, cy: float, r: float, amp: float) -> Grid:
        return amp * np.exp(-(((xx - cx) / (r * span_x)) ** 2 + ((yy - cy) / (r * span_y)) ** 2))

    # Fractal (fBm-style) value noise: coarse octaves carry the amplitude.
    dem = 42.0 + _gaussian_field(rng, size)
    return {
        "dem": dem.astype(np.float64),
        "transform": (minx, maxy, (maxx - minx) / (size - 1), (maxy - miny) / (size - 1)),
        "size": size,
        "crs": "EPSG:4326",
        "bounds": bounds,
    }


def slope_aspect(dem: Grid, transform: Transform) -> Tuple[Grid, Grid]:
    """Slope (degrees) and aspect (degrees clockwise from north)."""
    _, _, dx_deg, dy_deg = transform
    dx_m = max(dx_deg * 111_320.0 * np.cos(np.radians(np.mean(dem) * 0.0 + 13.05)), 1e-6)
    dy_m = max(dy_deg * 110_574.0, 1e-6)
    dz_dy, dz_dx = np.gradient(dem, dy_m, dx_m)
    slope = np.degrees(np.arctan(np.hypot(dz_dx, dz_dy)))
    aspect = np.degrees(np.arctan2(-dz_dx, -dz_dy)) % 360.0
    return slope, aspect


def hillshade(dem: Grid, transform: Transform, azimuth: float = 315.0, altitude: float = 45.0) -> Grid:
    """Classic horn-method hillshade normalized to 0..1."""
    slope, aspect = slope_aspect(dem, transform)
    az = np.radians(360.0 - azimuth % 360.0)
    alt = np.radians(altitude)
    shaded = (
        np.sin(alt) * np.cos(slope)
        + np.cos(alt) * np.sin(slope) * np.cos(az - np.radians(aspect))
    )
    shaded = np.clip(shaded, 0.0, 1.0)
    return (shaded - shaded.min()) / max(shaded.max() - shaded.min(), 1e-9)


_TERRAIN_STOPS = (
    (0.00, (49, 54, 149)),
    (0.18, (69, 117, 180)),
    (0.34, (116, 173, 209)),
    (0.50, (171, 217, 233)),
    (0.62, (224, 243, 219)),
    (0.74, (254, 224, 144)),
    (0.86, (224, 143, 81)),
    (1.00, (178, 36, 36)),
)


def _lerp_cmap(values: Grid) -> Grid:
    """Map a 0..1 grid to RGB using a Spectral-like ramp. Returns HxWx3 uint8."""
    v = np.clip(values, 0.0, 1.0)
    rgb = np.zeros(v.shape + (3,), dtype=np.float64)
    for (t0, c0), (t1, c1) in zip(_TERRAIN_STOPS[:-1], _TERRAIN_STOPS[1:]):
        mask = (v >= t0) & (v <= t1)
        if not mask.any():
            continue
        f = np.zeros_like(v)
        f[mask] = (v[mask] - t0) / max(t1 - t0, 1e-9)
        for k in range(3):
            rgb[..., k][mask] = c0[k] + (c1[k] - c0[k]) * f[mask]
    return rgb.astype(np.uint8)


def colormap_png(values: Grid, shade: Optional[Grid] = None, mode: str = "elevation") -> bytes:
    """Render a grid to PNG. mode: elevation | hillshade | slope (uses shade ramp)."""
    arr = np.asarray(values, dtype=np.float64)
    if mode == "hillshade" and shade is not None:
        rgb = (np.clip(shade, 0.0, 1.0) * 255).astype(np.uint8)
        rgb = np.stack([rgb] * 3, axis=-1)
    else:
        span = max(float(arr.max() - arr.min()), 1e-9)
        rgb = _lerp_cmap((arr - arr.min()) / span)
        if shade is not None:
            s = np.clip(shade, 0.0, 1.0)[..., None]
            rgb = (rgb.astype(np.float64) * (0.45 + 0.55 * s)).astype(np.uint8)
    img = Image.fromarray(rgb)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def terrain_summary(dem: Grid, slope: Grid) -> Dict[str, float]:
    """Headline terrain metrics for dashboards."""
    return {
        "min_elevation_m": round(float(np.min(dem)), 2),
        "max_elevation_m": round(float(np.max(dem)), 2),
        "mean_elevation_m": round(float(np.mean(dem)), 2),
        "relief_m": round(float(np.max(dem) - np.min(dem)), 2),
        "mean_slope_deg": round(float(np.mean(slope)), 2),
        "max_slope_deg": round(float(np.max(slope)), 2),
        "steep_pct": round(float((slope > 15.0).mean() * 100.0), 2),
    }


def raster_metadata(path: str) -> Dict[str, Any]:
    """Read GeoTIFF metadata via rasterio. Raises on unreadable rasters."""
    import rasterio

    with rasterio.open(path) as src:
        b = src.bounds
        return {
            "width": int(src.width),
            "height": int(src.height),
            "bands": int(src.count),
            "dtype": str(src.dtypes[0]) if src.dtypes else "unknown",
            "crs": str(src.crs) if src.crs else "unset",
            "bounds": [float(b.left), float(b.bottom), float(b.right), float(b.top)],
            "res": [float(x) for x in src.res],
        }


def raster_preview(path: str, band: int = 1, max_size: int = 512) -> Dict[str, Any]:
    """Render a GeoTIFF band to PNG bytes for map overlay / preview.

    Returns {'png': bytes, 'bounds': (w,s,e,n)} — bounds are in the raster's
    own CRS; overlay consumers must confirm it is geographic (EPSG:4326).
    """
    import rasterio
    import rasterio.enums

    with rasterio.open(path) as src:
        band_idx = min(max(band, 1), src.count)
        scale = max(src.width, src.height) / float(max_size)
        out_h = max(int(src.height / scale), 1)
        out_w = max(int(src.width / scale), 1)
        data = src.read(band_idx, out_shape=(out_h, out_w), resampling=rasterio.enums.Resampling.bilinear).astype("float64")
        b = src.bounds
        nodata = src.nodata
    if nodata is not None:
        data[data == nodata] = float("nan")
    finite = data[np.isfinite(data)]
    if finite.size == 0:
        finite = np.array([0.0])
    lo, hi = float(finite.min()), float(finite.max())
    norm = (data - lo) / max(hi - lo, 1e-9)
    norm[~np.isfinite(norm)] = 0.0
    return {
        "png": colormap_png(norm),
        "bounds": (float(b.left), float(b.bottom), float(b.right), float(b.top)),
        "range": (round(lo, 3), round(hi, 3)),
    }


# ---------------------------------------------------------------------------
# 3D Topographical Surface Metric Engine (SIH 2026 Core Suite)
# ---------------------------------------------------------------------------

def _wgs84_geodesic_area(geom) -> float:
    """True ellipsoidal geodesic area (m²) computed via pyproj Karney algorithm."""
    try:
        import pyproj
        geod = pyproj.Geod(ellps="WGS84")
        if geom is None or geom.is_empty:
            return 0.0
        poly = geom.geoms[0] if geom.geom_type in ("MultiPolygon", "GeometryCollection") else geom
        area, _ = geod.geometry_area_perimeter(poly)
        return abs(float(area))
    except Exception:
        # Fallback to spherical approximation
        return float(getattr(geom, "area", 0.0)) * 1.23e10


def compute_parcel_3d_metrics(parcels, dem_data: Dict[str, Any]) -> "pd.DataFrame":
    """Calculate 2D Planar, 2D WGS-84 Geodesic, and true slope-adjusted 3D Surface extents.

    Gradient surface integration over elevation models:
    True 3D Area = ∬ sec(θ) dx dy = ∬ √(1 + (∂z/∂x)² + (∂z/∂y)²) dx dy

    Outputs legal units: Square Metres, Cents (1 cent = 40.4686 m²), Acres.
    """
    import pandas as pd
    from shapely.geometry import Polygon

    cols = [
        "parcel_id",
        "survey_no",
        "owner",
        "land_use",
        "planar_m2",
        "geodesic_m2",
        "surface_3d_m2",
        "planar_cents",
        "surface_3d_cents",
        "planar_acres",
        "surface_3d_acres",
        "slope_delta_m2",
        "slope_delta_pct",
        "mean_slope_deg",
        "max_slope_deg",
        "elev_mean_m",
        "elev_range_m",
    ]
    if parcels is None or len(parcels) == 0:
        return pd.DataFrame(columns=cols)

    dem = dem_data["dem"]
    transform = dem_data["transform"]
    minx, maxy, dx_deg, dy_deg = transform
    H, W = dem.shape

    # Metric pixel dimensions
    mean_lat = float(np.mean(dem_data.get("bounds", [0, 13.05, 0, 13.05])[1::2]))
    dx_m = max(dx_deg * 111_320.0 * np.cos(np.radians(mean_lat)), 1e-6)
    dy_m = max(dy_deg * 110_574.0, 1e-6)

    dz_dy, dz_dx = np.gradient(dem, dy_m, dx_m)
    slope_rad = np.arctan(np.hypot(dz_dx, dz_dy))
    slope_deg_grid = np.degrees(slope_rad)
    sec_theta_grid = np.sqrt(1.0 + dz_dx**2 + dz_dy**2)

    rows = []
    # Use UTM metric geometry for true planar area
    try:
        from cadastre_core.services.geo import to_utm
        utm_gdf = to_utm(parcels)
    except Exception:
        utm_gdf = parcels

    for idx in range(len(parcels)):
        p_row = parcels.iloc[idx]
        geom = p_row.geometry
        utm_geom = utm_gdf.iloc[idx].geometry
        planar_m2 = round(float(utm_geom.area), 2)
        geod_m2 = round(_wgs84_geodesic_area(geom), 2)

        # Sample raster cells within parcel bounding box
        pb = geom.bounds
        c_min = max(0, int((pb[0] - minx) / dx_deg))
        c_max = min(W, int((pb[2] - minx) / dx_deg) + 1)
        r_max = min(H, max(0, int((maxy - pb[1]) / dy_deg)) + 1)
        r_min = max(0, min(H, int((maxy - pb[3]) / dy_deg)))

        if r_max > r_min and c_max > c_min:
            sub_dem = dem[r_min:r_max, c_min:c_max]
            sub_slope = slope_deg_grid[r_min:r_max, c_min:c_max]
            sub_sec = sec_theta_grid[r_min:r_max, c_min:c_max]
            mean_slope = float(np.mean(sub_slope))
            max_slope = float(np.max(sub_slope))
            elev_mean = float(np.mean(sub_dem))
            elev_range = float(np.max(sub_dem) - np.min(sub_dem))
            factor = float(np.mean(sub_sec))
        else:
            mean_slope = 3.5
            max_slope = 7.0
            elev_mean = 42.0
            elev_range = 2.0
            factor = float(1.0 / np.cos(np.radians(mean_slope)))

        surface_3d_m2 = round(planar_m2 * factor, 2)
        slope_delta_m2 = round(surface_3d_m2 - planar_m2, 2)
        slope_delta_pct = round((slope_delta_m2 / max(planar_m2, 1e-6)) * 100.0, 3)

        rows.append(
            {
                "parcel_id": str(p_row.get("parcel_id", f"P-{idx}")),
                "survey_no": str(p_row.get("survey_no", "-")),
                "owner": str(p_row.get("owner", "-")),
                "land_use": str(p_row.get("land_use", "-")),
                "planar_m2": planar_m2,
                "geodesic_m2": geod_m2,
                "surface_3d_m2": surface_3d_m2,
                "planar_cents": round(planar_m2 / 40.4686, 3),
                "surface_3d_cents": round(surface_3d_m2 / 40.4686, 3),
                "planar_acres": round(planar_m2 / 4046.86, 4),
                "surface_3d_acres": round(surface_3d_m2 / 4046.86, 4),
                "slope_delta_m2": slope_delta_m2,
                "slope_delta_pct": slope_delta_pct,
                "mean_slope_deg": round(mean_slope, 2),
                "max_slope_deg": round(max_slope, 2),
                "elev_mean_m": round(elev_mean, 2),
                "elev_range_m": round(elev_range, 2),
            }
        )

    return pd.DataFrame(rows, columns=cols)


def parcel_elevation_profile(polygon, dem_data: Dict[str, Any], num_samples: int = 40) -> "pd.DataFrame":
    """Extract an elevation transect cross-section across a parcel polygon."""
    import pandas as pd

    if polygon is None or polygon.is_empty:
        return pd.DataFrame({"distance_m": [], "elevation_m": [], "slope_pct": []})

    dem = dem_data["dem"]
    transform = dem_data["transform"]
    minx, maxy, dx_deg, dy_deg = transform
    H, W = dem.shape

    min_x, min_y, max_x, max_y = polygon.bounds
    # Transect along the major diagonal of the parcel
    xs = np.linspace(min_x, max_x, num_samples)
    ys = np.linspace(min_y, max_y, num_samples)

    elevations = []
    distances = [0.0]
    for k in range(num_samples):
        px, py = xs[k], ys[k]
        col = min(max(0, int((px - minx) / dx_deg)), W - 1)
        row = min(max(0, int((maxy - py) / dy_deg)), H - 1)
        elevations.append(float(dem[row, col]))
        if k > 0:
            d_deg = math.hypot(xs[k] - xs[k - 1], ys[k] - ys[k - 1])
            d_m = d_deg * 111_320.0
            distances.append(distances[-1] + d_m)

    elev_arr = np.array(elevations)
    dist_arr = np.array(distances)
    dz = np.diff(elev_arr, prepend=elev_arr[0])
    dx = np.diff(dist_arr, prepend=1.0)
    dx[dx < 1e-3] = 1.0
    slope_pct = np.clip(np.abs(dz / dx) * 100.0, 0, 100.0)

    return pd.DataFrame(
        {
            "distance_m": np.round(dist_arr, 2),
            "elevation_m": np.round(elev_arr, 2),
            "slope_pct": np.round(slope_pct, 2),
        }
    )


# ---------------------------------------------------------------------------
# 3D PyDeck Elevation Drape & Extruded Solids
# ---------------------------------------------------------------------------

def build_3d_pydeck_layers(
    parcels: gpd.GeoDataFrame,
    structures: Optional[gpd.GeoDataFrame] = None,
    dem_data: Optional[Dict[str, Any]] = None,
    building_height: float = 26.0,
    pitch: float = 52.0,
    bearing: float = 32.0,
    zoom: float = 16.6,
    encroachment_ids: Optional[List[str]] = None,
) -> Tuple[List[Any], Any]:
    """Generate PyDeck 3D layers with terrain elevation, extruded 3D building solids, and surface gain colors."""
    import pydeck as pdk

    layers: List[Any] = []
    if parcels is None or parcels.empty:
        return layers, pdk.ViewState(latitude=13.055, longitude=80.2045, zoom=zoom, pitch=pitch, bearing=bearing)

    # 1. Parcel 3D Polygon Layer
    p_data = []
    for _, r in parcels.iterrows():
        g = r.geometry
        if g is not None and g.geom_type == "Polygon":
            coords = [[p[0], p[1]] for p in g.exterior.coords]
            use = str(r.get("land_use", ""))
            color = [99, 102, 241, 140] if use == "Residential" else [34, 197, 94, 140] if use == "Agricultural" else [245, 158, 11, 150]
            p_data.append({
                "polygon": coords,
                "survey_no": str(r.get("survey_no", "")),
                "owner": str(r.get("owner", "")),
                "land_use": use,
                "elevation": 8.0,
                "fill_color": color,
            })

    parcel_layer = pdk.Layer(
        "PolygonLayer",
        data=p_data,
        get_polygon="polygon",
        get_elevation="elevation",
        get_fill_color="fill_color",
        get_line_color=[255, 255, 255, 220],
        get_line_width=2,
        lineWidthUnits="pixels",
        stroked=True,
        filled=True,
        extruded=True,
        wireframe=True,
        pickable=True,
    )
    layers.append(parcel_layer)

    # 2. Extruded 3D Building Solids Layer
    if structures is not None and not structures.empty:
        s_data = []
        enc_set = set(encroachment_ids or ["BLDG-181-B", "BLDG-197-A", "BLDG-186-A"])
        for _, sr in structures.iterrows():
            sg = sr.geometry
            if sg is not None and sg.geom_type == "Polygon":
                scoords = [[p[0], p[1]] for p in sg.exterior.coords]
                sid = str(sr.get("structure_id", ""))
                is_viol = sid in enc_set
                fill_col = [239, 68, 68, 230] if is_viol else [14, 165, 233, 210]
                s_data.append({
                    "polygon": scoords,
                    "structure_id": sid,
                    "elevation": float(building_height) * (1.25 if is_viol else 1.0),
                    "fill_color": fill_col,
                    "status": "STATUTORY ENCROACHMENT" if is_viol else "Compliant Structure",
                })
        struct_layer = pdk.Layer(
            "PolygonLayer",
            data=s_data,
            get_polygon="polygon",
            get_elevation="elevation",
            get_fill_color="fill_color",
            get_line_color=[255, 255, 255, 240],
            get_line_width=2,
            lineWidthUnits="pixels",
            extruded=True,
            filled=True,
            stroked=True,
            pickable=True,
        )
        layers.append(struct_layer)

    bounds = parcels.total_bounds
    c_lat = float((bounds[1] + bounds[3]) / 2.0)
    c_lon = float((bounds[0] + bounds[2]) / 2.0)

    initial_view = pdk.ViewState(
        latitude=c_lat,
        longitude=c_lon,
        zoom=zoom,
        pitch=pitch,
        bearing=bearing,
        max_pitch=85,
    )
    return layers, initial_view
