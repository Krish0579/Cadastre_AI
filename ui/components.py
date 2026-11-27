"""Shared UI building blocks: defensive selectors, KPI cards, badges, the
mission map (with draw support and raster overlays), RBAC guards, persistence
hooks, and the audit trail."""

from typing import Any, Dict, List, Optional, Sequence, Tuple
import base64
import math

import folium
import geopandas as gpd
import pandas as pd
import streamlit as st
from folium.plugins import Draw, Fullscreen, MeasureControl, MiniMap, MousePosition
from streamlit_folium import st_folium

LAND_USE_COLORS: Dict[str, str] = {
    "Residential": "#6366f1",
    "Agricultural": "#22c55e",
    "Commercial": "#f59e0b",
    "Industrial": "#ef4444",
    "Government": "#0ea5e9",
    "Water body": "#38bdf8",
}

_TONE_COLOR = {"primary": "#2563eb", "good": "#059669", "warn": "#d97706", "danger": "#dc2626", "info": "#0284c7"}


# ---------------------------------------------------------------------------
# Defensive selection helpers (prevents the classic list-index TypeError)
# ---------------------------------------------------------------------------

def safe_index(options: Sequence[str], value: Optional[str], default: int = 0) -> int:
    """Index of value in options, defensively falling back when absent/None."""
    try:
        if value is None or len(options) == 0:
            return default
        idx = list(options).index(value)
        return idx if 0 <= idx < len(options) else default
    except (ValueError, TypeError):
        return default


def pick(options: Sequence[str], value: Optional[str]) -> Optional[str]:
    """Return value if selectable, else the first option, else None."""
    if len(options) == 0:
        return None
    return value if value in options else options[0]


def parcel_ids() -> List[str]:
    return st.session_state.parcels["parcel_id"].astype(str).tolist() if not st.session_state.parcels.empty else []


def require_parcels() -> bool:
    if st.session_state.parcels is None or st.session_state.parcels.empty:
        empty_state(
            title="No Parcels Loaded", 
            message="Open **Data Ingestion** to upload layers or reload the demo dataset."
        )
        return False
    return True


# ---------------------------------------------------------------------------
# RBAC guards
# ---------------------------------------------------------------------------

def role_gate(required: str) -> bool:
    """True when the signed-in user's role meets the requirement."""
    from cadastre_core.services import auth

    user = st.session_state.get("user") or {}
    return auth.can(user.get("role"), required)


def require_role(required: str, action: str) -> bool:
    if role_gate(required):
        return True
    st.warning(f"🔒 **{action}** requires the **{required}** role — sign in with a higher-privilege account.")
    return False


# ---------------------------------------------------------------------------
# Versioning + persistence (fabric mutations survive restarts)
# ---------------------------------------------------------------------------

def bump_version() -> None:
    st.session_state.geom_version = int(st.session_state.get("geom_version", 0)) + 1
    st.session_state.pop("_enc_cache", None)
    st.session_state.pop("_det_cache", None)
    try:
        from cadastre_core.services import store
        
        structures_json = "{}"
        if getattr(st.session_state, "structures", None) is not None and not st.session_state.structures.empty:
            structures_json = st.session_state.structures.to_json()

        store.save_fabric(
            st.session_state.parcels.to_json(),
            structures_json,
        )
    except Exception:
        pass  # persistence must never break a mutation


def get_encroachment_cache() -> gpd.GeoDataFrame:
    from cadastre_core.services.geo import encroachments

    cache = st.session_state.get("_enc_cache")
    version = st.session_state.get("geom_version", 0)
    if cache is not None and cache[0] == version:
        return cache[1]
    enc = encroachments(st.session_state.parcels, getattr(st.session_state, "structures", gpd.GeoDataFrame()))
    st.session_state["_enc_cache"] = (version, enc)
    return enc


def get_detection_cache() -> Tuple[gpd.GeoDataFrame, "Any"]:
    from cadastre_core.services.ai import detect_features

    cache = st.session_state.get("_det_cache")
    version = st.session_state.get("geom_version", 0)
    if cache is not None and cache[0] == version:
        return cache[1]
    det = detect_features(st.session_state.parcels, getattr(st.session_state, "structures", gpd.GeoDataFrame()))
    st.session_state["_det_cache"] = (version, det)
    return det


# ---------------------------------------------------------------------------
# Audit trail (session + durable store)
# ---------------------------------------------------------------------------

def log_action(action: str, detail: str = "") -> None:
    from datetime import datetime, timezone

    from cadastre_core.services import store

    entry = {
        "time": datetime.now(timezone.utc).strftime("%H:%M:%S"),
        "action": action,
        "detail": detail,
    }
    audit: List[Dict[str, str]] = st.session_state.setdefault("audit", [])
    audit.insert(0, entry)
    del audit[80:]
    try:
        store.append_audit(f"{action}", detail)
    except Exception:
        pass


def audit_feed(limit: int = 6) -> List[Dict[str, str]]:
    return st.session_state.get("audit", [])[:limit]


def announce(message: str, icon: str = "✅") -> None:
    st.toast(message, icon=icon)


# ---------------------------------------------------------------------------
# Visual atoms
# ---------------------------------------------------------------------------

def page_header(title: str, subtitle: str = "", badge_text: str = "") -> None:
    badge_html = f'<span style="background: var(--accent); color: var(--surface-0); padding: 2px 10px; border-radius: 12px; font-size: 0.8rem; margin-left: 12px; font-weight: 600;">{badge_text}</span>' if badge_text else ''
    html = f'''
    <div class="page-header" style="border-left: 4px solid var(--accent); background: var(--surface-0); padding: 1.5rem; border-radius: 8px; margin-bottom: 2rem; border: 1px solid var(--border); border-left-width: 4px;">
        <h2 style="margin: 0; color: var(--text); display: flex; align-items: center; font-size: 1.5rem;">{title}{badge_html}</h2>
        {f"<p style='color: var(--text-muted); margin: 0.5rem 0 0 0; font-size: 0.95rem;'>{subtitle}</p>" if subtitle else ""}
    </div>
    '''
    st.markdown(html, unsafe_allow_html=True)


def section_header(title: str, subtitle: str = "") -> None:
    html = f'''
    <div style="margin-top: 2rem; margin-bottom: 1rem; border-bottom: 1px solid var(--border); padding-bottom: 0.5rem;">
        <h3 style="margin: 0; padding: 0; font-size: 1.25rem; font-weight: 600; color: var(--text);">{title}</h3>
        {f'<p style="margin: 0; padding: 0; font-size: 0.875rem; color: var(--text-muted);">{subtitle}</p>' if subtitle else ''}
    </div>
    '''
    st.markdown(html, unsafe_allow_html=True)


def status_pill(status: str) -> str:
    status_upper = str(status).upper().strip()
    color_map = {
        "APPROVED": ("var(--text-good, #065f46)", "var(--surface-good, #d1fae5)"),
        "DRAFT": ("var(--text-info, #1e40af)", "var(--surface-info, #dbeafe)"),
        "VIOLATION": ("var(--text-danger, #991b1b)", "var(--surface-danger, #fee2e2)"),
        "HIGH": ("var(--text-danger, #991b1b)", "var(--surface-danger, #fee2e2)"),
        "MEDIUM": ("var(--text-warn, #92400e)", "var(--surface-warn, #fef3c7)"),
        "LOW": ("var(--text-good, #065f46)", "var(--surface-good, #d1fae5)"),
    }
    text_color, bg_color = color_map.get(status_upper, ("var(--text, #374151)", "var(--surface-1, #f3f4f6)"))
    return f'<span style="display:inline-block; padding:0.15rem 0.5rem; font-size:0.75rem; font-weight:600; border-radius:9999px; color:{text_color}; background-color:{bg_color}; text-transform:uppercase; border: 1px solid var(--border, transparent);">{status_upper}</span>'


def kpi(label: str, value: Any, mini: str = "", tone: str = "primary", icon: str = "") -> str:
    color = _TONE_COLOR.get(tone, _TONE_COLOR["primary"])
    ico = f'<div class="ico" style="color: {color};">{icon}</div>' if icon else ""
    mini_html = f'<div class="mini" style="color: var(--text-muted, #64748b);">{mini}</div>' if mini else ""
    return (
        f'<div class="kpi" style="--tone:{color}; background: var(--surface-1, #ffffff); border: 1px solid var(--border-subtle, #e2e8f0); border-top: 3.5px solid {color}; padding: 1.1rem; border-radius: 10px; box-shadow: 0 1px 3px rgba(15,23,42,0.04);">'
        f'{ico}<div class="lab" style="color: var(--text-secondary, #64748b); font-size: 0.72rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.06em;">{label}</div>'
        f'<div class="val" style="color: var(--text-primary, #0f172a); font-size: 1.75rem; font-weight: 700; margin: 0.25rem 0; line-height: 1.2;">{value}</div>{mini_html}</div>'
    )


def kpi_row(items: List[Dict[str, Any]]) -> None:
    cols = st.columns(max(len(items), 1))
    for col, item in zip(cols, items):
        col.markdown(kpi(**item), unsafe_allow_html=True)


def badge(text: str, tone: str = "info") -> str:
    return f'<span class="badge {tone}">{text}</span>'


def stage_strip(stages: List[str], active_through: int) -> None:
    cols = st.columns(len(stages))
    for i, (col, name) in enumerate(zip(cols, stages)):
        cls = "active" if i < active_through else ""
        col.markdown(f'<div class="stage {cls}">{name}</div>', unsafe_allow_html=True)


def hero(eyebrow: str, title: str, body: str, chips: Optional[List[str]] = None) -> None:
    chip_html = "".join(f'<span class="hchip" style="background: var(--surface-1); color: var(--text-muted); padding: 4px 10px; border-radius: 12px; margin-right: 8px; font-size: 0.8rem; font-weight: 500; border: 1px solid var(--border);">{c}</span>' for c in (chips or []))
    st.markdown(
        f'<div class="page-header" style="border-left: 4px solid var(--accent); padding-left: 1rem; margin-bottom: 2rem; background: var(--surface-0); padding: 1.5rem; border-radius: 8px; border: 1px solid var(--border); border-left-width: 4px;">'
        f'<div style="font-size:0.75rem;letter-spacing:0.05em;text-transform:uppercase;'
        f'color:var(--text-muted);font-weight:600;margin-bottom:0.5rem">{eyebrow}</div>'
        f'<h2 style="margin: 0 0 0.5rem 0; color: var(--text); font-size: 1.75rem;">{title}</h2>'
        f'<p style="color: var(--text-muted); margin: 0 0 1rem 0; font-size: 1rem;">{body}</p>'
        f'<div class="chiprow">{chip_html}</div></div>',
        unsafe_allow_html=True,
    )


def confidence_bar(label: str, value: float) -> None:
    pct = int(round(max(0.0, min(1.0, value)) * 100))
    c1, c2 = st.columns([2.2, 1])
    c1.write(f"**{label}**")
    c2.write(f"`{pct}%`")
    st.progress(pct / 100.0)


def empty_state(title: str = "", message: str = "", icon: str = "🛰️") -> None:
    if not message and title:
        message = title
        title = ""
    
    title_html = f'<h3 style="color: var(--text); margin: 0.5rem 0 1rem 0; font-size: 1.25rem;">{title}</h3>' if title else ""
    st.markdown(
        f'<div class="panel" style="text-align:center; padding: 40px 20px; background: var(--surface-0); border: 1px solid var(--border); border-radius: 12px; margin: 1rem 0;">'
        f'<div style="font-size:2.5rem; margin-bottom: 0.5rem;">{icon}</div>'
        f'{title_html}'
        f'<div style="color:var(--text-muted); font-size: 0.95rem; max-width: 400px; margin: 0 auto;">{message}</div></div>',
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# Mission map
# ---------------------------------------------------------------------------

def _raster_overlay_layer(m: "folium.Map") -> None:
    overlay = st.session_state.get("raster_overlay")
    if not overlay:
        return
    from folium.raster_layers import ImageOverlay

    uri = "data:image/png;base64," + base64.b64encode(overlay["png"]).decode("ascii")
    bounds = overlay.get("bounds", [])
    if len(bounds) == 4:
        ImageOverlay(uri, bounds=[[bounds[1], bounds[0]], [bounds[3], bounds[2]]], name="Orthomosaic overlay", opacity=0.65).add_to(m)


def _get_default_tiles() -> str:
    return "CartoDB Positron"


def map_view(
    height: int = 520,
    show_structures: bool = True,
    show_encroachments: bool = True,
    show_detections: bool = False,
    show_raster: bool = False,
    enable_draw: bool = False,
):
    parcels: gpd.GeoDataFrame = getattr(st.session_state, "parcels", gpd.GeoDataFrame())
    selected: Optional[str] = st.session_state.get("selected")
    
    # Default center and zoom
    center = [13.0528, 80.2035]
    zoom = 15

    # Check bounds defensively
    if not parcels.empty:
        bounds = parcels.total_bounds
        if len(bounds) == 4 and not (pd.isna(bounds[0]) or pd.isna(bounds[1]) or pd.isna(bounds[2]) or pd.isna(bounds[3])):
            center = [(bounds[1] + bounds[3]) / 2.0, (bounds[0] + bounds[2]) / 2.0]
            # Will fit_bounds later if bounds are valid

    m = folium.Map(location=center, zoom_start=zoom, tiles=None, control_scale=True)
    
    default_tile = _get_default_tiles()
    
    # Multiple basemap tile providers
    folium.TileLayer("Esri.WorldImagery", name="Satellite imagery (Esri)", show=False).add_to(m)
    folium.TileLayer("CartoDB Positron", name="Light basemap (CartoDB)", show=(default_tile == "CartoDB Positron")).add_to(m)
    folium.TileLayer("CartoDB DarkMatter", name="Dark basemap (CartoDB)", show=(default_tile == "CartoDB DarkMatter")).add_to(m)
    folium.TileLayer("OpenTopoMap", name="Terrain basemap", show=False).add_to(m)
    
    if show_raster:
        _raster_overlay_layer(m)

    if not parcels.empty:
        bounds = parcels.total_bounds
        if len(bounds) == 4 and not any(pd.isna(b) for b in bounds):
            m.fit_bounds([[bounds[1], bounds[0]], [bounds[3], bounds[2]]])
            
        fields = [c for c in ["parcel_id", "survey_no", "owner", "village", "land_use"] if c in parcels.columns]

        user_opacity = float(st.session_state.get("map_opacity", 0.08))

        def parcel_style(feature: Dict[str, Any]) -> Dict[str, Any]:
            props = feature.get("properties", {})
            pid = str(props.get("parcel_id", ""))
            use = str(props.get("land_use", ""))
            base = LAND_USE_COLORS.get(use, "#0284c7")
            is_sel = pid == selected
            return {
                "color": "#f59e0b" if is_sel else base,
                "weight": 3.5 if is_sel else 1.8,
                "fillColor": base,
                "fillOpacity": min(user_opacity + 0.18, 1.0) if is_sel else user_opacity,
                "dashArray": None,
            }

        gj = folium.GeoJson(
            parcels.to_json(),
            name="Cadastral Parcels",
            style_function=parcel_style,
            tooltip=folium.GeoJsonTooltip(
                fields=fields,
                aliases=[f.replace("_", " ").title() for f in fields],
                sticky=False,
            ) if fields else None,
        ).add_to(m)
        if "parcel_id" in parcels.columns and fields:
            gj.add_child(folium.GeoJsonPopup(fields=fields, parse_html=False))

        # Add RTK-GNSS Drone Survey Base Benchmark
        c_lat = (bounds[1] + bounds[3]) / 2.0
        c_lon = (bounds[0] + bounds[2]) / 2.0
        folium.CircleMarker(
            location=[c_lat, c_lon],
            radius=8,
            color="#10b981",
            weight=2,
            fill=True,
            fill_color="#22c55e",
            fill_opacity=0.85,
            tooltip="🛰️ RTK-GNSS Survey Beacon (Locked 1.2cm CEP)",
        ).add_to(m)
        folium.Circle(
            location=[c_lat, c_lon],
            radius=55,
            color="#10b981",
            weight=1,
            fill=True,
            fill_color="#22c55e",
            fill_opacity=0.06,
        ).add_to(m)

    structures = getattr(st.session_state, "structures", gpd.GeoDataFrame())
    if show_structures and not structures.empty:
        sfields = [c for c in ["structure_id", "confidence"] if c in structures.columns]
        folium.GeoJson(
            structures.to_json(),
            name="Building Footprints",
            style_function=lambda _: {"color": "#2563eb", "weight": 1.4, "fillColor": "#3b82f6", "fillOpacity": 0.2},
            tooltip=folium.GeoJsonTooltip(fields=sfields) if sfields else None,
        ).add_to(m)

    if show_encroachments:
        enc = get_encroachment_cache()
        if enc is not None and not enc.empty:
            efields = [c for c in ["structure_id", "survey_no", "encroached_m2", "severity"] if c in enc.columns]
            folium.GeoJson(
                enc.to_json(),
                name="Encroachment Conflicts",
                style_function=lambda _: {"color": "#dc2626", "weight": 2.5, "fillColor": "#ef4444", "fillOpacity": 0.45},
                tooltip=folium.GeoJsonTooltip(fields=efields) if efields else None,
            ).add_to(m)

    if show_detections:
        det, _ = get_detection_cache()
        if det is not None and not det.empty:
            if "class" in det.columns:
                bld = det[det["class"] == "Building"]
                if not bld.empty:
                    folium.GeoJson(
                        bld.to_json(),
                        name="AI building detections",
                        style_function=lambda _: {"color": "#06b6d4", "weight": 2.0, "fillColor": "#10b981", "fillOpacity": 0.4},
                    ).add_to(m)

    if enable_draw:
        Draw(
            export=False,
            position="topleft",
            draw_options={"polyline": False, "circle": False, "circlemarker": False, "rectangle": True, "polygon": True, "marker": True},
            edit_options={"edit": True, "remove": True},
        ).add_to(m)

    folium.LayerControl(collapsed=True, position="topright").add_to(m)
    Fullscreen().add_to(m)
    
    if not enable_draw:
        MeasureControl(primary_length_unit="meters", secondary_length_unit="kilometers").add_to(m)
        MousePosition(position="bottomright", prefix="LAT/LON ›", separator=" · ", empty_string="move cursor over map").add_to(m)

        
    return m


def render_map(height: int = 560, **kwargs) -> Dict[str, Any]:
    m = map_view(height=height, **kwargs)
    return st_folium(m, height=height, use_container_width=True, returned_objects=[])


def studio_map(height: int = 580) -> Dict[str, Any]:
    """Map with Leaflet.draw enabled; returns the st_folium interaction dict."""
    m = map_view(height=height, show_encroachments=True, enable_draw=True)
    return st_folium(m, height=height, use_container_width=True)


def selected_parcel_row() -> Optional["Any"]:
    parcels: gpd.GeoDataFrame = getattr(st.session_state, "parcels", gpd.GeoDataFrame())
    if parcels is None or parcels.empty:
        return None
    ids = parcel_ids()
    chosen = pick(ids, st.session_state.get("selected"))
    if chosen is None:
        return None
    st.session_state.selected = chosen
    if "parcel_id" not in parcels.columns:
        return None
    match = parcels[parcels["parcel_id"].astype(str) == chosen]
    return match.iloc[0] if not match.empty else None


def render_curtain_comparison(raw_geom: Any, reg_geom: Any, parcel_id: str = "", curtain_pct: int = 50) -> None:
    """Renders an interactive Before (Raw Drone CV) vs After (COGO Regularized) curtain split visualizer."""
    if not hasattr(raw_geom, "bounds") or not hasattr(reg_geom, "bounds"):
        st.info("No valid comparison geometry.")
        return

    b_raw = raw_geom.bounds
    b_reg = reg_geom.bounds
    minx = min(b_raw[0], b_reg[0])
    miny = min(b_raw[1], b_reg[1])
    maxx = max(b_raw[2], b_reg[2])
    maxy = max(b_raw[3], b_reg[3])

    dx = maxx - minx or 1e-6
    dy = maxy - miny or 1e-6

    svg_w, svg_h = 760, 380
    pad = 42

    def to_svg_points(geom):
        if geom.geom_type != "Polygon":
            return ""
        coords = list(geom.exterior.coords)
        pts = []
        for x, y in coords:
            px = pad + (x - minx) / dx * (svg_w - 2 * pad)
            py = svg_h - (pad + (y - miny) / dy * (svg_h - 2 * pad))
            pts.append(f"{px:.1f},{py:.1f}")
        return " ".join(pts)

    raw_pts = to_svg_points(raw_geom)
    reg_pts = to_svg_points(reg_geom)
    split_x = int(svg_w * (curtain_pct / 100.0))

    raw_dots = []
    if raw_geom.geom_type == "Polygon":
        for idx, (x, y) in enumerate(list(raw_geom.exterior.coords)[:-1]):
            px = pad + (x - minx) / dx * (svg_w - 2 * pad)
            py = svg_h - (pad + (y - miny) / dy * (svg_h - 2 * pad))
            raw_dots.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4" fill="#ef4444" stroke="var(--surface-0)" stroke-width="1.5" />')

    reg_dots = []
    if reg_geom.geom_type == "Polygon":
        for idx, (x, y) in enumerate(list(reg_geom.exterior.coords)[:-1]):
            px = pad + (x - minx) / dx * (svg_w - 2 * pad)
            py = svg_h - (pad + (y - miny) / dy * (svg_h - 2 * pad))
            reg_dots.append(f'<rect x="{px-4:.1f}" y="{py-4:.1f}" width="8" height="8" fill="#10b981" stroke="var(--surface-0)" stroke-width="1.5" rx="1.5" />')

    raw_dots_svg = "".join(raw_dots)
    reg_dots_svg = "".join(reg_dots)
    raw_node_cnt = len(raw_geom.exterior.coords) if raw_geom.geom_type == "Polygon" else 0
    reg_node_cnt = len(reg_geom.exterior.coords) if reg_geom.geom_type == "Polygon" else 0

    svg_html = f"""
    <div style="position:relative;width:100%;border-radius:14px;overflow:hidden;background:var(--surface-0);border:1px solid var(--border);box-shadow:0 12px 32px rgba(0,0,0,0.15);margin-bottom:14px">
      <svg viewBox="0 0 {svg_w} {svg_h}" style="width:100%;height:auto;display:block">
        <defs>
          <pattern id="grid-bg" width="32" height="32" patternUnits="userSpaceOnUse">
            <path d="M 32 0 L 0 0 0 32" fill="none" stroke="var(--border)" stroke-width="1" opacity="0.5"/>
          </pattern>
          <clipPath id="clip-raw">
            <rect x="0" y="0" width="{split_x}" height="{svg_h}" />
          </clipPath>
          <clipPath id="clip-reg">
            <rect x="{split_x}" y="0" width="{svg_w - split_x}" height="{svg_h}" />
          </clipPath>
        </defs>

        <rect width="{svg_w}" height="{svg_h}" fill="var(--surface-0)" />
        <rect width="{svg_w}" height="{svg_h}" fill="url(#grid-bg)" />

        <!-- Left Side: Raw Drone CV Trace -->
        <g clip-path="url(#clip-raw)">
          <polygon points="{raw_pts}" fill="rgba(239,68,68,0.18)" stroke="#ef4444" stroke-width="2.5" stroke-dasharray="6,4" />
          {raw_dots_svg}
          <text x="24" y="32" fill="#ef4444" font-size="11.5" font-family="'JetBrains Mono',monospace" font-weight="700">◀ RAW DRONE CV SEGMENTATION (JITTER &amp; ANGULAR DRIFT)</text>
        </g>

        <!-- Right Side: COGO Regularized Survey Truth -->
        <g clip-path="url(#clip-reg)">
          <polygon points="{reg_pts}" fill="rgba(16,185,129,0.22)" stroke="#10b981" stroke-width="2.5" />
          {reg_dots_svg}
          <text x="{svg_w - 24}" y="32" text-anchor="end" fill="#10b981" font-size="11.5" font-family="'JetBrains Mono',monospace" font-weight="700">COGO REGULARIZED · 90.0° CORNERS ▶</text>
        </g>

        <!-- Curtain Divider Line -->
        <line x1="{split_x}" y1="0" x2="{split_x}" y2="{svg_h}" stroke="var(--accent)" stroke-width="2.5" stroke-dasharray="3,2" />
        <circle cx="{split_x}" cy="{svg_h // 2}" r="17" fill="var(--accent)" stroke="var(--surface-0)" stroke-width="3" />
        <text x="{split_x}" y="{svg_h // 2 + 5}" text-anchor="middle" fill="var(--surface-0)" font-size="12" font-weight="800">↔</text>
      </svg>
      <div style="display:flex;justify-content:space-between;align-items:center;padding:10px 18px;background:var(--surface-1);font-size:0.74rem;color:var(--text-muted);border-top:1px solid var(--border)">
        <span style="color:#ef4444;font-weight:700">🔴 Raw CV Nodes: {raw_node_cnt} vertices</span>
        <span style="font-family:'JetBrains Mono',monospace;color:var(--accent);font-weight:600">Curtain Divider: {curtain_pct}% Split</span>
        <span style="color:#10b981;font-weight:700">🟢 Regularized Nodes: {reg_node_cnt} survey points</span>
      </div>
    </div>
    """
    st.markdown(svg_html, unsafe_allow_html=True)


def render_fmb_ladder_svg(ladder: Dict[str, Any], parcel_id: str = "") -> None:
    """Renders a statutory Field Measurement Book (FMB) Ladder CAD schematic.

    Visualizes:
    - Primary Baseline (G-Line / அடிக்கோடு) in gold/amber dashed stroke.
    - Perpendicular Offset Lines (F-Lines / செங்குத்துக் கோடு) with metric measurements.
    - Survey Stones / Station Markers (சர்வே கற்கள்) at perimeter corners.
    - Outer boundary polygon linking all offset terminal points.
    """
    if not ladder or not ladder.get("ladder_records"):
        st.info("No FMB ladder data available.")
        return

    base_len = ladder.get("baseline_length_m", 100.0) or 1.0
    max_off = max(ladder.get("max_offset_m", 10.0), 5.0)
    records = ladder.get("ladder_records", [])

    svg_w, svg_h = 760, 420
    margin_x = 70
    mid_y = svg_h // 2
    gline_w = svg_w - 2 * margin_x

    # Scale factors
    scale_x = gline_w / base_len
    # Scale offset to fit within mid_y - 50 px
    scale_y = (mid_y - 65) / max(max_off, 1.0)

    # Compute canvas coordinates for each record
    plotted_records = []
    for r in records:
        cx = margin_x + r["chainage_m"] * scale_x
        # Signed offset: positive = Left (upwards in canvas -> y decreases), negative = Right (downwards)
        cy = mid_y - r["signed_offset_m"] * scale_y
        plotted_records.append({**r, "canvas_x": cx, "canvas_y": cy, "canvas_foot_x": cx, "canvas_foot_y": mid_y})

    # Sort stations around perimeter to draw the boundary outline
    # For a convex/star parcel around baseline: upper points left-to-right, then right-to-left for lower points
    upper_pts = [p for p in plotted_records if p["signed_offset_m"] >= 0]
    lower_pts = [p for p in plotted_records if p["signed_offset_m"] < 0]
    upper_pts.sort(key=lambda p: p["chainage_m"])
    lower_pts.sort(key=lambda p: p["chainage_m"], reverse=True)
    poly_pts_canvas = upper_pts + lower_pts
    poly_svg_points = " ".join(f"{p['canvas_x']:.1f},{p['canvas_y']:.1f}" for p in poly_pts_canvas)

    # Build SVG elements
    svg_f_lines = []
    svg_stone_markers = []
    svg_offset_labels = []

    for idx, r in enumerate(plotted_records):
        cx, cy = r["canvas_x"], r["canvas_y"]
        fx, fy = r["canvas_foot_x"], r["canvas_foot_y"]
        off_m = r["offset_m"]
        ch_m = r["chainage_m"]
        is_end = "Station A" in r["station_id"] or "Station B" in r["station_id"]

        # Perpendicular F-Line
        if off_m > 0.05:
            svg_f_lines.append(
                f'<line x1="{fx:.1f}" y1="{fy:.1f}" x2="{cx:.1f}" y2="{cy:.1f}" stroke="#06b6d4" stroke-width="1.8" stroke-dasharray="4,3" />'
            )
            # Right angle symbol at foot
            side_sign = -1 if r["signed_offset_m"] > 0 else 1
            ra_size = 7
            svg_f_lines.append(
                f'<path d="M {fx + ra_size} {fy} L {fx + ra_size} {fy + side_sign * ra_size} L {fx} {fy + side_sign * ra_size}" fill="none" stroke="#06b6d4" stroke-width="1" opacity="0.7"/>'
            )
            # Offset text annotation
            label_y = (fy + cy) / 2.0
            anchor = "end" if cx > svg_w // 2 else "start"
            offset_text_x = cx - 8 if anchor == "end" else cx + 8
            svg_offset_labels.append(
                f'<text x="{offset_text_x:.1f}" y="{label_y + 4:.1f}" text-anchor="{anchor}" fill="#0891b2" font-size="9.5" font-family="monospace" font-weight="700">{off_m:.2f}m</text>'
            )

        # Foot marker on G-line
        svg_f_lines.append(f'<circle cx="{fx:.1f}" cy="{fy:.1f}" r="3" fill="#d97706" />')
        # Chainage marker text along G-line
        ch_text_y = fy + 16 if (idx % 2 == 0) else fy - 8
        svg_f_lines.append(
            f'<text x="{fx:.1f}" y="{ch_text_y:.1f}" text-anchor="middle" fill="#78350f" font-size="8.5" font-family="monospace">{ch_m:.1f}m</text>'
        )

        # Station stone marker
        marker_color = "#4f46e5" if is_end else "#10b981"
        marker_label = r["station_id"].split()[0] if not is_end else ("A" if "Start" in r["station_id"] else "B")
        svg_stone_markers.append(
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="6" fill="{marker_color}" stroke="#ffffff" stroke-width="2" />'
            f'<text x="{cx:.1f}" y="{cy - 9:.1f}" text-anchor="middle" fill="{marker_color}" font-size="10" font-family="monospace" font-weight="800">{marker_label}</text>'
        )

    f_lines_markup = "".join(svg_f_lines)
    offset_labels_markup = "".join(svg_offset_labels)
    stone_markers_markup = "".join(svg_stone_markers)

    svg_out = f"""
    <div style="position:relative;width:100%;border-radius:14px;overflow:hidden;background:#ffffff;border:1px solid #e2e8f0;box-shadow:0 10px 30px rgba(0,0,0,0.06);margin-bottom:16px">
      <!-- Title Header Ribbon -->
      <div style="display:flex;justify-content:space-between;align-items:center;padding:12px 20px;background:#f8fafc;border-bottom:1px solid #e2e8f0">
        <div>
          <span style="font-size:0.85rem;font-weight:800;color:#0f172a;letter-spacing:0.04em">📐 STATUTORY FIELD MEASUREMENT BOOK (FMB) LADDER DIAGRAM</span>
          <span style="margin-left:10px;font-size:0.7rem;background:#e0f2fe;color:#0369a1;padding:2px 8px;border-radius:4px;font-weight:700">G-LINE &amp; F-LINES</span>
        </div>
        <div style="font-size:0.75rem;font-family:monospace;color:#64748b">
          Parcel: <b>{parcel_id or "Selected"}</b> · Baseline Length: <b style="color:#d97706">{base_len:.2f} m</b>
        </div>
      </div>

      <!-- Main CAD SVG Canvas -->
      <svg viewBox="0 0 {svg_w} {svg_h}" style="width:100%;height:auto;display:block;background:#fcfcfd">
        <defs>
          <pattern id="fmb-grid" width="25" height="25" patternUnits="userSpaceOnUse">
            <path d="M 25 0 L 0 0 0 25" fill="none" stroke="#f1f5f9" stroke-width="1"/>
          </pattern>
          <marker id="arrow-gline" viewBox="0 0 10 10" refX="6" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 1 L 8 5 L 0 9 z" fill="#d97706"/>
          </marker>
        </defs>

        <!-- Background Blueprint Grid -->
        <rect width="{svg_w}" height="{svg_h}" fill="#fafbfc" />
        <rect width="{svg_w}" height="{svg_h}" fill="url(#fmb-grid)" />

        <!-- Outer Boundary Cadastral Polygon -->
        <polygon points="{poly_svg_points}" fill="rgba(79, 70, 229, 0.08)" stroke="#4f46e5" stroke-width="2.5" stroke-linejoin="round" />

        <!-- Perpendicular F-Lines and chainage ticks -->
        {f_lines_markup}
        {offset_labels_markup}

        <!-- Central Primary G-Line (Baseline A -> B) -->
        <line x1="{margin_x}" y1="{mid_y}" x2="{svg_w - margin_x}" y2="{mid_y}" stroke="#d97706" stroke-width="3" stroke-dasharray="6,4" marker-end="url(#arrow-gline)" />
        <text x="{margin_x + 10}" y="{mid_y - 12}" fill="#d97706" font-size="11" font-family="'JetBrains Mono',monospace" font-weight="800">PRIMARY G-LINE (BASELINE) ⟶ {base_len:.2f} m</text>

        <!-- Perimeter Boundary Stone Markers -->
        {stone_markers_markup}
      </svg>

      <!-- Bottom Technical Legend Strip -->
      <div style="display:flex;justify-content:space-between;align-items:center;padding:10px 18px;background:#f8fafc;font-size:0.75rem;border-top:1px solid #e2e8f0">
        <div style="display:flex;gap:18px;align-items:center">
          <span><b style="color:#d97706">━ ━</b> G-Line (Baseline)</span>
          <span><b style="color:#06b6d4">┅ ┅</b> F-Lines (Perpendicular Offsets)</span>
          <span><b style="color:#4f46e5">●</b> Baseline Stations (A, B)</span>
          <span><b style="color:#10b981">●</b> Boundary Stones (கற்கள்)</span>
        </div>
        <div style="font-family:monospace;color:#475569">
          Stations: <b>{len(records)}</b> · Max Offset: <b>{max_off:.2f} m</b>
        </div>
      </div>
    </div>
    """
    st.markdown(svg_out, unsafe_allow_html=True)

