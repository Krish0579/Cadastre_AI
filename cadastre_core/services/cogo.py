"""Closed-form Coordinate Geometry (COGO) utilities.

Plane-survey computations in a local metric grid (Easting, Northing):
traverse computation, closure error, compass-rule (Bowditch) adjustment,
shoelace areas and bearing formatting. All functions are pure and typed.
"""

from typing import Any, Dict, List, Optional, Tuple

import math

from shapely.geometry import Polygon

Point = Tuple[float, float]
Course = Dict[str, float]


def destination(start: Point, bearing: float, length: float) -> Point:
    """Offset a point by a bearing (degrees from north, clockwise) and length (m)."""
    r = math.radians(bearing % 360.0)
    return (start[0] + length * math.sin(r), start[1] + length * math.cos(r))


def traverse(start: Point, courses: List[Course]) -> List[Point]:
    """Walk a sequence of {bearing, length} courses, returning every vertex.

    The result has len(courses) + 1 points; the last point is the raw
    (unadjusted) end of the traverse.
    """
    pts: List[Point] = [start]
    cur: Point = start
    for c in courses:
        cur = destination(
            cur,
            float(c.get("bearing", 0.0) or 0.0),
            max(0.0, float(c.get("length", 0.0) or 0.0)),
        )
        pts.append(cur)
    return pts


def distance(a: Point, b: Point) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def closure_error(points: List[Point]) -> float:
    """Distance between the first and last vertex of a (closed) traverse."""
    if len(points) < 2:
        return 0.0
    return distance(points[-1], points[0])


def bearing_between(a: Point, b: Point) -> float:
    """Forward bearing from a to b, degrees clockwise from grid north."""
    return math.degrees(math.atan2(b[0] - a[0], b[1] - a[1])) % 360.0


def shoelace_area(points: List[Point]) -> float:
    """Signed shoelace area (m^2) of a ring; positive when counter-clockwise."""
    n = len(points)
    if n < 3:
        return 0.0
    total = 0.0
    for i in range(n):
        x1, y1 = points[i]
        x2, y2 = points[(i + 1) % n]
        total += x1 * y2 - x2 * y1
    return total / 2.0


def polygon_from_points(points: List[Point]) -> Optional[Polygon]:
    """Build a valid polygon from traverse vertices, or None if impossible."""
    if len(points) < 4:
        return None
    ring = list(points) if points[0] == points[-1] else list(points) + [points[0]]
    p = Polygon(ring)
    if p.is_valid:
        return p
    try:
        q = p.buffer(0)
    except Exception:
        return None
    if q.is_valid and not q.is_empty:
        return q
    return None


def close_loop(courses: List[Course], start: Point) -> List[Course]:
    """Append the implicit closing course so a traverse forms a closed loop."""
    end = traverse(start, courses)[-1]
    gap = distance(end, start)
    if gap < 1e-9:
        return list(courses)
    closing: Course = {"bearing": bearing_between(end, start), "length": gap}
    return list(courses) + [closing]


def bowditch_adjust(start: Point, courses: List[Course]) -> Dict[str, Any]:
    """Compass-rule (Bowditch) adjustment of a closed-link traverse.

    Misclosure is distributed over courses proportionally to their length.
    Returns adjusted vertices, adjusted courses (with per-course corrections),
    closure before/after, enclosed area and perimeter.
    """
    raw = traverse(start, courses)
    dx = raw[-1][0] - start[0]
    dy = raw[-1][1] - start[1]
    before = math.hypot(dx, dy)
    total = sum(max(0.0, float(c.get("length", 0.0) or 0.0)) for c in courses)
    if total <= 0.0:
        total = 1.0

    adjusted: List[Course] = []
    for c in courses:
        length = max(0.0, float(c.get("length", 0.0) or 0.0))
        theta = math.radians(float(c.get("bearing", 0.0) or 0.0) % 360.0)
        d_e = length * math.sin(theta) - dx * length / total
        d_n = length * math.cos(theta) - dy * length / total
        length_adj = math.hypot(d_e, d_n)
        bearing_adj = math.degrees(math.atan2(d_e, d_n)) % 360.0 if length_adj > 1e-12 else 0.0
        adjusted.append(
            {
                "bearing": bearing_adj,
                "length": length_adj,
                "length_raw": length,
                "d_e_corr": -dx * length / total,
                "d_n_corr": -dy * length / total,
            }
        )

    pts = traverse(start, adjusted)
    after = closure_error(pts)
    ring = pts[:-1] if len(pts) > 1 and closure_error(pts) < 1e-6 else pts
    area = abs(shoelace_area(ring))
    return {
        "points": pts,
        "courses": adjusted,
        "closure_before": before,
        "closure_after": after,
        "area_m2": area,
        "perimeter_m": sum(float(c["length"]) for c in adjusted),
    }


def format_dms(deg: float) -> str:
    """Format decimal degrees as D° M' S.S" (for survey annotations)."""
    deg = deg % 360.0
    d = int(deg)
    m_float = (deg - d) * 60.0
    m = int(m_float)
    s = (m_float - m) * 60.0
    return f"{d}\u00b0{m:02d}'{s:04.1f}\""


def angular_misclosure(courses: List[Course]) -> Dict[str, Any]:
    """Angular check for a closed traverse via deflection (turn) angles.

    At each station the right deflection between the incoming and outgoing
    course is ``(bearing_i - bearing_{i-1}) mod 360``. For any closed,
    non-crossing traverse the deflections must sum to exactly 360°; the
    excess/deficit is the angular misclosure.
    """
    n = len(courses)
    if n < 3:
        return {"turns_deg": [], "sum_deg": 0.0, "required_deg": 360.0, "misclosure_deg": 0.0, "per_station_deg": 0.0}
    bearings = [float(c["bearing"]) % 360.0 for c in courses]
    turns = [round((bearings[i] - bearings[i - 1]) % 360.0, 6) for i in range(n)]
    total = sum(turns)
    misclosure = total - 360.0
    return {
        "turns_deg": turns,
        "sum_deg": round(total, 4),
        "required_deg": 360.0,
        "misclosure_deg": round(misclosure, 4),
        "per_station_deg": round(-misclosure / n, 6),
    }


def balance_bearings(courses: List[Course], rotation_deg: float) -> List[Course]:
    """Rotate every course bearing by the angular correction (grid azimuth shift)."""
    return [{**c, "bearing": (float(c["bearing"]) + rotation_deg) % 360.0} for c in courses]


# ---------------------------------------------------------------------------
# Deterministic COGO Regularization Engine (SIH 2026 Core Suite)
# ---------------------------------------------------------------------------

def convert_land_units(area_m2: float) -> Dict[str, float]:
    """Convert square metres into statutory Indian revenue and metric units.

    1 Cent = 40.4686 m²
    1 Acre = 100 Cents = 4046.86 m²
    1 Hectare = 10,000 m² = 2.471 Acres
    1 Square Foot = 0.092903 m² (1 m² = 10.76391 sq ft)
    1 Guntha = 101.17 m² (used in peri-urban records)
    """
    a = max(0.0, float(area_m2))
    return {
        "sq_meters": round(a, 2),
        "cents": round(a / 40.4686, 3),
        "acres": round(a / 4046.86, 4),
        "sq_feet": round(a * 10.76391, 2),
        "hectares": round(a / 10000.0, 4),
        "gunthas": round(a / 101.17, 3),
    }


def _point_line_dist(pt: Point, line_start: Point, line_end: Point) -> float:
    """Perpendicular distance from a point to a 2D line segment."""
    x0, y0 = pt
    x1, y1 = line_start
    x2, y2 = line_end
    seg_len_sq = (x2 - x1) ** 2 + (y2 - y1) ** 2
    if seg_len_sq < 1e-12:
        return math.hypot(x0 - x1, y0 - y1)
    num = abs((y2 - y1) * x0 - (x2 - x1) * y0 + x2 * y1 - y2 * x1)
    return num / math.sqrt(seg_len_sq)


def douglas_peucker_simplify(points: List[Point], tolerance_m: float = 0.5) -> List[Point]:
    """Ramer-Douglas-Peucker line simplification to eliminate drone-tracing vertex jitter.

    Preserves critical topological survey corners while removing redundant, jittery nodes.
    """
    if len(points) <= 2:
        return list(points)

    is_closed = distance(points[0], points[-1]) < 1e-6
    work_pts = list(points[:-1]) if is_closed else list(points)
    n = len(work_pts)
    if n <= 3:
        return list(points)

    # For closed polygons, find point farthest from line connecting index 0 and mid
    def _rdp(pts: List[Point], tol: float) -> List[Point]:
        if len(pts) <= 2:
            return pts
        dmax = 0.0
        idx = 0
        start, end = pts[0], pts[-1]
        for i in range(1, len(pts) - 1):
            d = _point_line_dist(pts[i], start, end)
            if d > dmax:
                dmax = d
                idx = i
        if dmax > tol:
            rec1 = _rdp(pts[: idx + 1], tol)
            rec2 = _rdp(pts[idx:], tol)
            return rec1[:-1] + rec2
        else:
            return [start, end]

    if is_closed:
        # Split at the opposite diagonal vertex (maximum distance from start)
        farthest_idx = 1
        max_d = 0.0
        p0 = work_pts[0]
        for i in range(1, n):
            d = distance(p0, work_pts[i])
            if d > max_d:
                max_d = d
                farthest_idx = i
        chain1 = _rdp(work_pts[: farthest_idx + 1], tolerance_m)
        chain2 = _rdp(work_pts[farthest_idx:] + [work_pts[0]], tolerance_m)
        simplified = chain1[:-1] + chain2
        if simplified[0] != simplified[-1]:
            simplified.append(simplified[0])
        return simplified if len(simplified) >= 4 else points
    else:
        return _rdp(points, tolerance_m)



def orthogonal_snap_angles(points: List[Point], tolerance_deg: float = 12.0) -> List[Point]:
    """Snap near-right-angle corners (within 90° ± tolerance_deg) to exact 90° survey corners.

    Eliminates angular distortion from manual digitization on cadastral plots.
    """
    if len(points) < 4:
        return list(points)

    is_closed = distance(points[0], points[-1]) < 1e-6
    pts = list(points[:-1]) if is_closed else list(points)
    n = len(pts)
    if n < 3:
        return list(points)

    snapped = list(pts)
    for i in range(n):
        prev_pt = snapped[(i - 1) % n]
        curr_pt = snapped[i]
        next_pt = snapped[(i + 1) % n]

        b_in = bearing_between(prev_pt, curr_pt)
        b_out = bearing_between(curr_pt, next_pt)
        turn = (b_out - b_in) % 360.0

        # Check if turn is close to 90° (right) or 270° (left)
        target_turn = None
        if abs(turn - 90.0) <= tolerance_deg:
            target_turn = 90.0
        elif abs(turn - 270.0) <= tolerance_deg:
            target_turn = 270.0

        if target_turn is not None:
            ideal_bearing = (b_in + target_turn) % 360.0
            dist_out = distance(curr_pt, next_pt)
            new_next = destination(curr_pt, ideal_bearing, dist_out)
            # Smoothly blend to avoid runaway propagation
            snapped[(i + 1) % n] = (
                curr_pt[0] + dist_out * math.sin(math.radians(ideal_bearing)),
                curr_pt[1] + dist_out * math.cos(math.radians(ideal_bearing)),
            )

    if is_closed:
        # Close loop cleanly
        snapped.append(snapped[0])
    return snapped


def cogo_regularize_polygon(
    polygon: Polygon,
    dp_tolerance: float = 0.5,
    snap_90: bool = True,
    snap_tolerance_deg: float = 12.0,
) -> Polygon:
    """End-to-end deterministic COGO regularization pipeline for cadastral parcels.

    1. Extracts exterior vertices
    2. Eliminates jitter via Douglas-Peucker reduction
    3. Snaps near-orthogonal corners to 90.0°
    4. Enforces closed-loop mathematical closure
    5. Returns a regularized, legally defensible Shapely polygon
    """
    if polygon is None or polygon.is_empty:
        return polygon

    coords = list(polygon.exterior.coords)
    if len(coords) < 4:
        return polygon

    # Step 1: Douglas-Peucker simplification
    simplified = douglas_peucker_simplify(coords, tolerance_m=dp_tolerance)
    if len(simplified) < 4:
        simplified = coords

    # Step 2: Orthogonal corner snapping
    if snap_90 and len(simplified) >= 4:
        regularized_pts = orthogonal_snap_angles(simplified, tolerance_deg=snap_tolerance_deg)
    else:
        regularized_pts = simplified

    # Step 3: Closed-form polygon reconstruction
    reg_poly = polygon_from_points(regularized_pts)
    if reg_poly is not None and reg_poly.is_valid and not reg_poly.is_empty and reg_poly.area > 0:
        return reg_poly

    # Fallback to buffer(0) or original if degenerated
    try:
        buffered = polygon.buffer(0)
        if buffered.is_valid and not buffered.is_empty:
            return buffered
    except Exception:
        pass
    return polygon


def compute_fmb_ladder(polygon: Polygon) -> Dict[str, Any]:
    """Reconstructs the statutory Field Measurement Book (FMB) Ladder Diagram.

    In Indian Cadastral Survey (Tamil Nadu, Karnataka, AP, etc.), an FMB parcel is
    measured relative to a primary baseline (G-Line) with perpendicular offsets (F-Lines).

    1. Identifies the maximum span across boundary vertices as the primary G-Line (A -> B).
    2. Projects every boundary vertex perpendicularly onto the G-Line.
    3. Calculates station chainage (m), perpendicular offset distance (m), and side (Left / Right).
    4. Produces the statutory FMB Ladder Schedule table matching Taluk Survey records.
    """
    if polygon is None or polygon.is_empty:
        return {}

    raw_coords = list(polygon.exterior.coords)[:-1]
    if len(raw_coords) < 3:
        return {}

    # Check if geographic (lat/lon) or planar metric (UTM / local grid)
    # A single cadastral parcel in degrees has a span << 1.0 degree
    span_x = max(c[0] for c in raw_coords) - min(c[0] for c in raw_coords)
    span_y = max(c[1] for c in raw_coords) - min(c[1] for c in raw_coords)
    is_geographic = (
        all(-180.0 <= c[0] <= 180.0 and -90.0 <= c[1] <= 90.0 for c in raw_coords)
        and span_x < 0.20
        and span_y < 0.20
    )
    if is_geographic:
        # Local tangent plane conversion to metric metres
        mean_lat = sum(c[1] for c in raw_coords) / len(raw_coords)
        cos_lat = math.cos(math.radians(mean_lat))
        min_x = min(c[0] for c in raw_coords)
        min_y = min(c[1] for c in raw_coords)
        pts_m = [
            ((c[0] - min_x) * 111320.0 * cos_lat, (c[1] - min_y) * 110574.0)
            for c in raw_coords
        ]
    else:
        pts_m = [(float(c[0]), float(c[1])) for c in raw_coords]

    n = len(pts_m)
    # Find pair with maximum distance for G-Line baseline
    max_d = -1.0
    idx_a, idx_b = 0, 1
    for i in range(n):
        for j in range(i + 1, n):
            d = distance(pts_m[i], pts_m[j])
            if d > max_d:
                max_d = d
                idx_a, idx_b = i, j

    pt_a = pts_m[idx_a]
    pt_b = pts_m[idx_b]
    base_len = max_d
    if base_len < 1e-3:
        return {}

    # Direction vectors: unit vector u along baseline, normal vector n to the left
    ux = (pt_b[0] - pt_a[0]) / base_len
    uy = (pt_b[1] - pt_a[1]) / base_len
    nx = -uy
    ny = ux

    ladder_records: List[Dict[str, Any]] = []
    for i, p in enumerate(pts_m):
        vx = p[0] - pt_a[0]
        vy = p[1] - pt_a[1]
        s = vx * ux + vy * uy       # chainage along baseline
        d_perp = vx * nx + vy * ny  # signed perpendicular offset

        # Foot of perpendicular on G-line
        foot_x = pt_a[0] + s * ux
        foot_y = pt_a[1] + s * uy

        if i == idx_a:
            st_id = "Station A (G-Line Start)"
            side = "Baseline Station"
        elif i == idx_b:
            st_id = "Station B (G-Line End)"
            side = "Baseline Station"
        else:
            st_id = f"Stone {i + 1}"
            if abs(d_perp) < 0.10:
                side = "On Baseline"
            elif d_perp > 0:
                side = "Left"
            else:
                side = "Right"

        ladder_records.append({
            "station_id": st_id,
            "orig_idx": i,
            "chainage_m": round(float(s), 2),
            "offset_m": round(abs(float(d_perp)), 2),
            "signed_offset_m": round(float(d_perp), 2),
            "side": side,
            "foot_x": round(float(foot_x), 2),
            "foot_y": round(float(foot_y), 2),
            "station_x": round(float(p[0]), 2),
            "station_y": round(float(p[1]), 2),
            "raw_lon": raw_coords[i][0],
            "raw_lat": raw_coords[i][1],
        })

    # Sort strictly by chainage along G-Line
    ladder_records.sort(key=lambda r: r["chainage_m"])

    import pandas as pd
    schedule_df = pd.DataFrame([
        {
            "Station ID": r["station_id"],
            "Chainage (m)": f"{r['chainage_m']:.2f} m",
            "Offset (m)": f"{r['offset_m']:.2f} m",
            "Side": r["side"],
            "Easting (Local)": f"{r['station_x']:.2f}",
            "Northing (Local)": f"{r['station_y']:.2f}",
        }
        for r in ladder_records
    ])

    max_offset = max(r["offset_m"] for r in ladder_records) if ladder_records else 0.0

    return {
        "baseline_length_m": round(base_len, 2),
        "start_station_m": (round(pt_a[0], 2), round(pt_a[1], 2)),
        "end_station_m": (round(pt_b[0], 2), round(pt_b[1], 2)),
        "max_offset_m": round(max_offset, 2),
        "station_count": n,
        "ladder_records": ladder_records,
        "schedule_df": schedule_df,
    }


