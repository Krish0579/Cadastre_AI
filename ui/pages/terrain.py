"""3D Topographical Surface Metric Engine — SIH 2026 Core Suite.

Calculates 2D planar, 2D WGS-84 ellipsoidal geodesic, and true slope-adjusted
3D surface extents using numerical gradient surface integration over elevation models.
"""

from typing import Tuple

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

from cadastre_core.services.terrain import (
    colormap_png,
    compute_parcel_3d_metrics,
    hillshade,
    parcel_elevation_profile,
    slope_aspect,
    synthetic_dem,
    terrain_summary,
)
from ui.components import (
    hero,
    kpi_row,
    log_action,
    parcel_ids,
    pick,
    render_map,
    require_parcels,
    safe_index,
)


def _dem_cache_key(bounds: Tuple[float, float, float, float]) -> Tuple[Tuple[float, float, float, float], int]:
    return (tuple(round(v, 5) for v in bounds), int(st.session_state.get("geom_version", 0)))


def render() -> None:
    hero(
        "3D Topographical Surface Metric Engine",
        "Elevation, Slopes & True 3D Land Extents",
        "Calculates 2D planar, 2D WGS-84 ellipsoidal geodesic, and true slope-adjusted 3D surface extents "
        "using numerical gradient surface integration over digital elevation models (DEMs). "
        "Essential for mountainous, undulating, and rural SVAMITVA survey blocks.",
        ["Gradient Surface Integration", "WGS-84 Geodesic Area", "3D Slope Extent", "Elevation Transects", "Cents & Acres"],
    )
    st.write("")

    if not require_parcels():
        return

    parcels = st.session_state.parcels
    minx, miny, maxx, maxy = parcels.total_bounds
    pad_x = max((maxx - minx) * 0.18, 0.0005)
    pad_y = max((maxy - miny) * 0.18, 0.0005)
    bounds = (minx - pad_x, miny - pad_y, maxx + pad_x, maxy + pad_y)

    cache = st.session_state.get("_terrain_cache")
    key = _dem_cache_key(bounds)
    if cache is not None and cache[0] == key:
        dem_data = cache[1]
    else:
        dem_data = synthetic_dem(bounds, size=160)
        st.session_state["_terrain_cache"] = (key, dem_data)
        log_action("DEM build", f"Grid {dem_data['size']}² over fabric extent")

    dem = dem_data["dem"]
    transform = dem_data["transform"]
    slope, aspect = slope_aspect(dem, transform)
    shade = hillshade(dem, transform)
    summary = terrain_summary(dem, slope)

    # Compute 3D surface metrics for all parcels
    metrics_df = compute_parcel_3d_metrics(parcels, dem_data)

    tot_planar_m2 = metrics_df["planar_m2"].sum()
    tot_3d_m2 = metrics_df["surface_3d_m2"].sum()
    tot_gain_m2 = tot_3d_m2 - tot_planar_m2
    tot_gain_pct = (tot_gain_m2 / max(tot_planar_m2, 1.0)) * 100.0

    tot_planar_cents = tot_planar_m2 / 40.4686
    tot_3d_cents = tot_3d_m2 / 40.4686

    # ── Top Headline KPI Strip ────────────────────────────────────────────────
    kpi_row(
        [
            {
                "label": "2D Planar Extent",
                "value": f"{tot_planar_cents:.1f} cents",
                "mini": f"{tot_planar_m2:,.0f} m² (flat map)",
                "tone": "primary",
                "icon": "📐",
            },
            {
                "label": "True 3D Surface Extent",
                "value": f"{tot_3d_cents:.1f} cents",
                "mini": f"{tot_3d_m2:,.0f} m² (slope integrated)",
                "tone": "good",
                "icon": "⛰️",
            },
            {
                "label": "Topographical Gain",
                "value": f"+{tot_gain_m2:,.1f} m²",
                "mini": f"+{tot_gain_pct:.3f}% physical land expansion",
                "tone": "warn" if tot_gain_m2 > 10.0 else "info",
                "icon": "📈",
            },
            {
                "label": "Mean Block Slope",
                "value": f"{summary['mean_slope_deg']:.2f}°",
                "mini": f"max {summary['max_slope_deg']:.1f}° gradient",
                "tone": "info",
                "icon": "📊",
            },
            {
                "label": "Terrain Relief",
                "value": f"{summary['relief_m']:.1f} m",
                "mini": f"{summary['min_elevation_m']}m – {summary['max_elevation_m']}m AMSL",
                "tone": "good",
                "icon": "🏔️",
            },
        ]
    )
    st.write("")

    # ── Main Tabs ────────────────────────────────────────────────────────────
    tab1, tab_3d, tab2, tab3, tab4 = st.tabs([
        "🔍 Single Parcel 3D Explorer",
        "🌐 Interactive 3D Terrain Drape (Deck.gl)",
        "📋 Village 3D Cadastral Register",
        "🛰️ Cadastral Fabric Map",
        "🎨 Analytical Shaded Relief Rasters",
    ])

    # ── Tab 1: Single Parcel 3D Explorer ────────────────────────────────────
    with tab1:
        st.markdown("#### 🔍 Parcel-Level 3D Surface Extent & Elevation Profile")
        st.caption(
            "In undulating and hilly terrain, traditional 2D flat-map cartography underestimates the actual usable "
            "surface area. The 3D Topographical Surface Engine integrates slope gradient vectors across the digital elevation model."
        )

        ids = parcel_ids()
        chosen = pick(ids, st.session_state.get("selected"))
        col_sel, col_empty = st.columns([1.5, 2.5])
        with col_sel:
            chosen = st.selectbox("Select Parcel to Analyze", ids, index=safe_index(ids, chosen), key="dem_p_sel")
            st.session_state.selected = chosen

        p_data = metrics_df[metrics_df["parcel_id"] == chosen].iloc[0]
        p_row = parcels[parcels["parcel_id"] == chosen].iloc[0]

        st.write("")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric(
            label="2D Planar Area (Deed)",
            value=f"{p_data['planar_cents']:.2f} Cents",
            delta=f"{p_data['planar_m2']:,.1f} m²",
        )
        c2.metric(
            label="2D WGS-84 Geodesic",
            value=f"{p_data['geodesic_m2']/40.4686:.2f} Cents",
            delta=f"{p_data['geodesic_m2']:,.1f} m²",
        )
        c3.metric(
            label="True 3D Surface Extent",
            value=f"{p_data['surface_3d_cents']:.2f} Cents",
            delta=f"+{p_data['slope_delta_m2']:.1f} m² (+{p_data['slope_delta_pct']:.3f}%)",
        )
        c4.metric(
            label="Mean Slope & Relief",
            value=f"{p_data['mean_slope_deg']:.1f}°",
            delta=f"{p_data['elev_range_m']:.1f}m relief (avg {p_data['elev_mean_m']:.1f}m)",
        )

        st.write("")
        # Interactive Elevation Profile Transect
        prof = parcel_elevation_profile(p_row.geometry, dem_data, num_samples=40)
        if not prof.empty:
            st.markdown("##### 📈 Elevation Transect Across Parcel Diagonal")
            chart = (
                alt.Chart(prof)
                .mark_area(opacity=0.65, color="#4f46e5", line={"color": "#312e81", "width": 2})
                .encode(
                    x=alt.X("distance_m:Q", title="Transect Distance (m)"),
                    y=alt.Y("elevation_m:Q", title="Elevation AMSL (m)", scale=alt.Scale(zero=False)),
                    tooltip=["distance_m", "elevation_m", "slope_pct"],
                )
                .properties(height=260)
            )
            st.altair_chart(chart, use_container_width=True)

    # ── Tab: Interactive 3D Terrain Drape (Deck.gl / PyDeck) ─────────────────
    with tab_3d:
        st.markdown("#### 🌐 Interactive 3D Cadastral Globe & Architectural Solids")
        st.caption(
            "High-performance 3D perspective visualization (Deck.gl engine). "
            "Select camera flight presets or hold Command (⌘) / Ctrl and drag to pan, tilt pitch, and rotate azimuth."
        )

        import pydeck as pdk
        from cadastre_core.services.terrain import build_3d_pydeck_layers

        ctrl_c1, ctrl_c2 = st.columns([2.2, 1.4])
        with ctrl_c1:
            cam_preset = st.radio(
                "3D Camera Flight Perspective",
                [
                    "📐 Oblique Survey (45°)",
                    "🦅 Nadir Ortho (0° Top-Down)",
                    "🏢 Street Encroachment Angle (65°)",
                    "🔄 Cinematic Horizon (75°)",
                ],
                horizontal=True,
                key="cam_preset_sel",
            )
        with ctrl_c2:
            bldg_h = st.slider("🏢 Building Extrusion Scale", 6.0, 50.0, 26.0, 2.0, format="%.0fm", key="bldg_h_slider")

        # Map preset to pitch, bearing, and zoom
        if "Nadir" in cam_preset:
            p_val, b_val, z_val = 0.0, 0.0, 16.8
        elif "Street" in cam_preset:
            p_val, b_val, z_val = 65.0, 72.0, 17.2
        elif "Cinematic" in cam_preset:
            p_val, b_val, z_val = 75.0, 125.0, 16.2
        else:
            p_val, b_val, z_val = 48.0, 34.0, 16.6

        structures = getattr(st.session_state, "structures", None)
        layers, initial_view = build_3d_pydeck_layers(
            parcels,
            structures,
            dem_data,
            building_height=bldg_h,
            pitch=p_val,
            bearing=b_val,
            zoom=z_val,
        )

        st.pydeck_chart(
            pdk.Deck(
                layers=layers,
                initial_view_state=initial_view,
                tooltip={
                    "html": "<b>{survey_no}</b><br/>{owner}<br/>Status: <b>{status}</b>",
                    "style": {"color": "white", "backgroundColor": "#0f172a", "fontSize": "12px", "padding": "6px 12px", "borderRadius": "8px"},
                },
            ),
            use_container_width=True,
        )

        c_3d1, c_3d2 = st.columns(2)
        with c_3d1:
            st.info("💡 **Interactive 3D Navigation**: Left click and drag to pan. **Cmd (⌘) / Ctrl + click & drag** to tilt pitch up to 85° and rotate azimuth. Scroll to zoom.")
        with c_3d2:
            st.success(f"⛰️ **Topographical Drape Status**: {len(parcels)} parcels draped over elevation model with {len(structures) if structures is not None else 0} extruded 3D structural solids (Red = Encroachment, Cyan = Compliant).")

    # ── Tab 2: Village 3D Cadastral Register ─────────────────────────────────
    with tab2:
        st.markdown("#### 📋 Statutory 3D Cadastral Register")
        st.caption(
            "Comparative schedule of surveyed plots detailing flat cartographic extent versus legally defensible 3D topographical surface extent."
        )
        show_cols = [
            "survey_no",
            "parcel_id",
            "owner",
            "land_use",
            "planar_cents",
            "surface_3d_cents",
            "planar_m2",
            "surface_3d_m2",
            "slope_delta_m2",
            "slope_delta_pct",
            "mean_slope_deg",
            "elev_mean_m",
        ]
        display_df = metrics_df[show_cols].rename(
            columns={
                "survey_no": "Survey #",
                "parcel_id": "Parcel ID",
                "owner": "Owner",
                "land_use": "Land Use",
                "planar_cents": "2D Cents",
                "surface_3d_cents": "3D Cents",
                "planar_m2": "2D Area (m²)",
                "surface_3d_m2": "3D Surface (m²)",
                "slope_delta_m2": "Δ Area (m²)",
                "slope_delta_pct": "Slope Gain %",
                "mean_slope_deg": "Slope (°)",
                "elev_mean_m": "AMSL (m)",
            }
        )
        st.dataframe(display_df, use_container_width=True, hide_index=True)

        csv_data = metrics_df.to_csv(index=False)
        st.download_button(
            "📥 Export 3D Topographical Register (CSV)",
            data=csv_data,
            file_name="cadastreai_3d_surface_register.csv",
            mime="text/csv",
        )

    # ── Tab 3: Cadastral Fabric Map ──────────────────────────────────────────
    with tab3:
        st.markdown("#### 🛰️ Terrain-Integrated Cadastral Map")
        render_map(height=520, show_structures=True, show_encroachments=False)

    # ── Tab 4: Analytical Shaded Relief Rasters ──────────────────────────────
    with tab4:
        st.markdown("#### 🎨 Analytical Elevation, Hillshade & Slope Surfaces")
        c_r1, c_r2 = st.columns(2)
        with c_r1:
            st.image(
                colormap_png(dem, shade=shade, mode="elevation"),
                use_container_width=True,
                caption="Digital Elevation Model (DEM) with Shaded Relief (Spectral Hypsometric Tint)",
            )
        with c_r2:
            st.image(
                colormap_png(slope, mode="elevation"),
                use_container_width=True,
                caption="Slope Angle Magnitude (Horn's Method, degrees)",
            )
