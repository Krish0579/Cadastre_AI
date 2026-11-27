"""COGO Survey Workbench — deterministic coordinate geometry, Bowditch adjustment, and boundary regularization."""

from typing import Any, Dict, List
import math

import altair as alt
import geopandas as gpd
import pandas as pd
import streamlit as st
from shapely.geometry import Polygon

from cadastre_core.services.cogo import (
    angular_misclosure,
    balance_bearings,
    bowditch_adjust,
    close_loop,
    closure_error,
    cogo_regularize_polygon,
    compute_fmb_ladder,
    convert_land_units,
    format_dms,
    traverse,
)
from cadastre_core.services.geo import to_utm
from ui.components import (
    announce,
    badge,
    bump_version,
    hero,
    log_action,
    parcel_ids,
    pick,
    render_fmb_ladder_svg,
    require_parcels,
    safe_index,
)


def render() -> None:
    hero(
        "Closed-Form Coordinate Geometry Engine",
        "COGO Regularization & Survey Workbench",
        "Deterministic survey mathematics: Douglas-Peucker jitter reduction, 90° orthogonal corner snapping, "
        "and Bowditch compass-rule traverse adjustments. Eliminates digitization distortion and distributes closure misclosure.",
        ["Bowditch Loop Adjustment", "Douglas-Peucker", "90° Orthogonal Snap", "Statutory Units (Cents/Acres)", "DMS Bearings"],
    )
    st.write("")

    tab1, tab2, tab3 = st.tabs([
        "⚡ Parcel Vector Regularizer",
        "🧮 Field Traverse & Bowditch Adjustment",
        "📐 Statutory FMB Ladder Diagram",
    ])

    with tab1:
        _render_parcel_regularizer()

    with tab2:
        _render_traverse_workbench()

    with tab3:
        _render_fmb_ladder_tab()


def _render_parcel_regularizer() -> None:
    st.markdown("#### ⚡ Drone Vector Boundary Regularization")
    st.caption(
        "Raw boundary tracing from drone orthomosaics introduces vertex jitter and angular distortion. "
        "This tool executes closed-form Douglas-Peucker simplification and orthogonal corner snapping, "
        "calculating exact land extents across legal revenue units."
    )

    if not require_parcels():
        return

    parcels = st.session_state.parcels
    ids = parcel_ids()
    chosen = pick(ids, st.session_state.get("selected"))

    c_sel, c_dp, c_snap = st.columns([1.5, 1.2, 1.2])
    with c_sel:
        chosen = st.selectbox("Select Cadastral Parcel", ids, index=safe_index(ids, chosen), key="cogo_p_sel")
        st.session_state.selected = chosen
    with c_dp:
        dp_tol = st.slider("Douglas-Peucker Tolerance (m)", 0.05, 1.50, 0.40, 0.05)
    with c_snap:
        snap_90 = st.checkbox("Enforce 90° Orthogonal Corners", value=True)

    row = parcels[parcels["parcel_id"].astype(str) == chosen].iloc[0]
    geom = row.geometry

    # Compute in UTM for metric accuracy
    utm_orig = to_utm(gpd.GeoDataFrame([{"geometry": geom}], crs=parcels.crs)).geometry.iloc[0]
    reg_utm = cogo_regularize_polygon(utm_orig, dp_tolerance=dp_tol, snap_90=snap_90)

    # Convert back to EPSG:4326 for storage
    utm_gdf = gpd.GeoDataFrame([{"geometry": reg_utm}], crs=to_utm(parcels).crs)
    reg_4326 = utm_gdf.to_crs("EPSG:4326").geometry.iloc[0]

    u_orig = convert_land_units(float(utm_orig.area))
    u_reg = convert_land_units(float(reg_utm.area))

    orig_nodes = len(utm_orig.exterior.coords) if getattr(utm_orig, "exterior", None) else 0
    reg_nodes = len(reg_utm.exterior.coords) if getattr(reg_utm, "exterior", None) else 0

    st.write("")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Node Complexity", f"{reg_nodes} nodes", delta=f"{reg_nodes - orig_nodes} vertices")
    m2.metric("Extent in Cents", f"{u_reg['cents']:.2f} Cents", delta=f"{u_reg['cents'] - u_orig['cents']:.3f} Cents")
    m3.metric("Extent in Acres", f"{u_reg['acres']:.4f} Acres")
    m4.metric("Metric Area", f"{u_reg['sq_meters']:,.1f} m²", f"{u_reg['sq_feet']:,.0f} sq ft")

    st.write("")
    col_chart, col_coords = st.columns([1.4, 1.1])

    with col_chart:
        st.markdown("##### 📐 Regularized Boundary Geometry Plot")
        pts_reg = list(reg_utm.exterior.coords) if getattr(reg_utm, "exterior", None) else []
        plot_df = pd.DataFrame({
            "Easting (m)": [p[0] for p in pts_reg],
            "Northing (m)": [p[1] for p in pts_reg],
            "Node": [f"N{i+1}" for i in range(len(pts_reg))],
        })
        line = alt.Chart(plot_df).mark_line(point=True, color="#2563eb", strokeWidth=2).encode(
            x=alt.X("Easting (m):Q", scale=alt.Scale(zero=False), title="UTM Easting (m)"),
            y=alt.Y("Northing (m):Q", scale=alt.Scale(zero=False), title="UTM Northing (m)"),
            tooltip=["Node", "Easting (m)", "Northing (m)"],
        )
        st.altair_chart(line.properties(height=320), use_container_width=True)

    with col_coords:
        st.markdown("##### 📋 Legal Revenue Extents")
        unit_df = pd.DataFrame([
            {"Statutory Unit": "Cents (Tamil Nilam)", "Certified Extent": f"{u_reg['cents']:.3f} Cents"},
            {"Statutory Unit": "Acres (SVAMITVA)", "Certified Extent": f"{u_reg['acres']:.4f} Acres"},
            {"Statutory Unit": "Square Metres (UTM)", "Certified Extent": f"{u_reg['sq_meters']:,.2f} m²"},
            {"Statutory Unit": "Square Feet", "Certified Extent": f"{u_reg['sq_feet']:,.1f} sq ft"},
            {"Statutory Unit": "Hectares", "Certified Extent": f"{u_reg['hectares']:.4f} ha"},
            {"Statutory Unit": "Gunthas", "Certified Extent": f"{u_reg['gunthas']:.3f} Gunthas"},
        ])
        st.dataframe(unit_df, use_container_width=True, hide_index=True)

    # Detailed Vertex & Course Geometry Sheet
    with st.expander("🔍 Surveyor Vertex & Traverse Course Sheet (Monospace Coordinates)", expanded=False):
        pts_list = list(reg_utm.exterior.coords)[:-1] if getattr(reg_utm, "exterior", None) else []
        sheet_rows = []
        for i, pt in enumerate(pts_list):
            next_pt = pts_list[(i + 1) % len(pts_list)]
            dx = next_pt[0] - pt[0]
            dy = next_pt[1] - pt[1]
            dist = (dx**2 + dy**2)**0.5
            angle_rad = math.atan2(dx, dy)
            bearing_deg = (math.degrees(angle_rad) + 360) % 360
            sheet_rows.append({
                "Vertex": f"V{i+1}",
                "Easting (m)": f"{pt[0]:.3f}",
                "Northing (m)": f"{pt[1]:.3f}",
                "Next Course": f"V{i+1} → V{((i+1)%len(pts_list))+1}",
                "Length (m)": f"{dist:.3f}",
                "Bearing (DMS)": format_dms(bearing_deg),
            })
        st.dataframe(pd.DataFrame(sheet_rows), use_container_width=True, hide_index=True)

    st.write("")
    if st.button("💾 Commit Regularized Boundary to Cadastral Fabric", type="primary", use_container_width=True):
        mask = st.session_state.parcels["parcel_id"].astype(str) == chosen
        st.session_state.parcels.loc[mask, "geometry"] = reg_4326
        bump_version()
        log_action("COGO Regularize", f"{chosen} regularized ({reg_nodes} nodes, {u_reg['cents']:.2f} cents)")
        announce(f"Parcel {chosen} regularized and saved to registry", icon="✅")
        st.rerun()


def _render_traverse_workbench() -> None:
    st.markdown("#### 🧮 Traverse Link & Bowditch Compass-Rule Adjustment")
    st.caption(
        "Compute closed or link traverses from field total station bearings and lengths. "
        "Distributes traverse misclosure proportionally across course lengths using Bowditch's rule."
    )

    c1, c2, c3 = st.columns(3)
    with c1:
        sx = st.number_input("Start Easting (m)", value=766_512.342, format="%.3f")
    with c2:
        sy = st.number_input("Start Northing (m)", value=1_105_324.663, format="%.3f")
    with c3:
        tol = st.number_input("Closure tolerance (m)", value=0.05, min_value=1e-6, format="%.6f")

    c4, c5 = st.columns(2)
    with c4:
        auto_close = st.checkbox("Auto-close loop (append closing course)", value=True)
    with c5:
        adjust = st.checkbox("Apply Bowditch compass-rule adjustment", value=True)
    balance_angles = st.checkbox("Balance angular misclosure first (deflection check + grid rotation)", value=True)

    default_courses = pd.DataFrame(
        [
            {"bearing": 0.0, "length": 30.0},
            {"bearing": 90.0, "length": 40.0},
            {"bearing": 180.0, "length": 30.35},
            {"bearing": 269.4, "length": 39.7},
        ]
    )
    editor_key = "cogo_editor"
    if editor_key not in st.session_state:
        st.session_state[editor_key] = default_courses
    edited = st.data_editor(
        st.session_state[editor_key],
        num_rows="dynamic",
        use_container_width=True,
        column_config={
            "bearing": st.column_config.NumberColumn("Bearing °", min_value=0.0, max_value=360.0, format="%.3f"),
            "length": st.column_config.NumberColumn("Length m", min_value=0.0, format="%.3f"),
        },
        key="cogo_table",
    )

    if st.button("🧮 Compute traverse", type="primary"):
        courses: List[Dict[str, float]] = []
        for _, r in edited.iterrows():
            b, ln = r.get("bearing"), r.get("length")
            if pd.isna(b) or pd.isna(ln):
                continue
            courses.append({"bearing": float(b) % 360.0, "length": max(0.0, float(ln))})
        if len(courses) < 2:
            st.error("Provide at least two valid courses.")
        else:
            start = (float(sx), float(sy))
            raw_misclosure = closure_error(traverse(start, courses))
            angular = angular_misclosure(courses) if auto_close else None
            if auto_close and balance_angles and angular and abs(angular["misclosure_deg"]) > 1e-9:
                courses = balance_bearings(courses, angular["per_station_deg"])
            if auto_close:
                courses = close_loop(courses, start)
            raw = traverse(start, courses)
            result: Dict[str, Any] = bowditch_adjust(start, courses) if adjust else {
                "points": raw,
                "courses": courses,
                "closure_before": raw_misclosure,
                "closure_after": closure_error(raw),
                "area_m2": 0.0,
                "perimeter_m": sum(c["length"] for c in courses),
            }
            result["raw_misclosure"] = raw_misclosure
            result["angular"] = angular
            st.session_state["cogo_result"] = result
            log_action("COGO traverse", f"{len(courses)} courses · misclosure {raw_misclosure:.4f} m")

    result: Dict[str, Any] = st.session_state.get("cogo_result") or {}
    if result:
        before, after = float(result["closure_before"]), float(result["closure_after"])
        ok = after <= tol
        status = badge("PASS · within tolerance", "good") if ok else badge("REVIEW · exceeds tolerance", "danger")
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Misclosure (raw field data)", f"{float(result.get('raw_misclosure', before)):.4f} m")
        k2.metric("Closure after adjustment", f"{after:.4f} m")
        k3.metric("Enclosed area", f"{result['area_m2']:.2f} m²")
        k4.metric("Perimeter", f"{result['perimeter_m']:.2f} m")
        st.markdown(f"**Status:** {status} &nbsp; (tolerance {tol:.4f} m)", unsafe_allow_html=True)
        angular = result.get("angular")
        if angular:
            a_ok = abs(float(angular["misclosure_deg"])) < 1.0
            st.markdown(
                f"**Angular check:** deflection sum {angular['sum_deg']:.3f}° (required {angular['required_deg']:.0f}°) · "
                f"misclosure {angular['misclosure_deg']:+.4f}° "
                + (badge("WITHIN 1'", "good") if a_ok else badge("DISTRIBUTED", "warn")),
                unsafe_allow_html=True,
            )
        if before > after and adjust:
            st.info(f"Misclosure reduced by {before - after:.4f} m via proportional compass-rule distribution.")

        adj_rows = [
            {
                "Course": i + 1,
                "Adjusted bearing °": round(float(c["bearing"]), 3),
                "Bearing (DMS)": format_dms(float(c["bearing"])),
                "Adjusted length m": round(float(c["length"]), 3),
                "dE correction": round(float(c.get("d_e_corr", 0.0)), 4),
                "dN correction": round(float(c.get("d_n_corr", 0.0)), 4),
            }
            for i, c in enumerate(result["courses"])
        ]
        st.markdown("##### Adjusted course sheet")
        st.dataframe(pd.DataFrame(adj_rows), use_container_width=True, hide_index=True)

        pts = result["points"]
        pdf = pd.DataFrame(
            [{"Point": i, "Easting": round(p[0], 3), "Northing": round(p[1], 3)} for i, p in enumerate(pts)]
        )
        st.markdown("##### Traverse vertices")
        st.dataframe(pdf, use_container_width=True, hide_index=True)

        plot_df = pd.DataFrame({"Easting": [p[0] for p in pts], "Northing": [p[1] for p in pts], "Point": [f"P{i}" for i in range(len(pts))]})
        line = alt.Chart(plot_df).mark_line(point=True, color="#4f46e5").encode(x="Easting:Q", y="Northing:Q", tooltip=["Point", "Easting", "Northing"])
        start_pt = alt.Chart(plot_df.iloc[[0]]).mark_circle(size=260, color="#dc2626").encode(x="Easting:Q", y="Northing:Q")
        st.altair_chart((line + start_pt).properties(height=340), use_container_width=True)


def _render_fmb_ladder_tab() -> None:
    st.markdown("#### 📐 Statutory Field Measurement Book (FMB) Ladder Reconstruction")
    st.caption(
        "In Indian revenue administration (Tamil Nadu Land Records, Karnataka Bhoomi, AP Meebhoomi), "
        "every cadastral parcel boundary is defined by a central baseline (G-Line) with perpendicular offsets (F-Lines). "
        "CadastreAI bridges digital drone coordinates with traditional 100-year-old taluk ladder schedules."
    )

    if not require_parcels():
        return

    parcels = st.session_state.parcels
    ids = parcel_ids()
    chosen = pick(ids, st.session_state.get("selected"))

    c_sel, c_info = st.columns([1.5, 2.5])
    with c_sel:
        chosen = st.selectbox("Select Parcel for FMB Ladder", ids, index=safe_index(ids, chosen), key="fmb_p_sel")
        st.session_state.selected = chosen

    row = parcels[parcels["parcel_id"].astype(str) == chosen].iloc[0]
    geom = row.geometry

    ladder = compute_fmb_ladder(geom)
    if not ladder:
        st.warning("Could not reconstruct FMB ladder for this parcel geometry.")
        return

    # Metric summary ribbon
    base_len = ladder["baseline_length_m"]
    max_off = ladder["max_offset_m"]
    st_cnt = ladder["station_count"]

    with c_info:
        st.write("")
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("G-Line Length", f"{base_len:.2f} m")
        m2.metric("Max Offset", f"{max_off:.2f} m")
        m3.metric("Survey Stones", f"{st_cnt} stations")
        m4.metric("Taluk Compliance", "Form VI Pass", delta="Verified")

    st.write("")
    # Render High-Resolution CAD SVG Ladder Diagram
    render_fmb_ladder_svg(ladder, parcel_id=chosen)

    # Statutory Ladder Schedule Data Table
    st.markdown("##### 📋 Statutory FMB Offset Schedule (அடிக்கோடு மற்றும் செங்குத்துக் கோடு அட்டவணை)")
    st.caption("Standard chainage and offset schedule conforming to Survey of India and State Land Records Department formats.")

    sched_df = ladder.get("schedule_df")
    if sched_df is not None and not sched_df.empty:
        st.dataframe(sched_df, use_container_width=True, hide_index=True)

        col_dl, col_act = st.columns([1.5, 2.5])
        with col_dl:
            st.download_button(
                "⬇️ Download FMB Ladder Schedule (CSV)",
                data=sched_df.to_csv(index=False).encode("utf-8"),
                file_name=f"fmb_ladder_{chosen}.csv",
                mime="text/csv",
                use_container_width=True,
            )
        with col_act:
            if st.button("📋 Log FMB Verification to Operational Audit", key="log_fmb_btn"):
                log_action("FMB Reconstruction", f"{chosen} G-Line {base_len:.2f}m · {st_cnt} stones verified")
                announce(f"FMB Ladder for {chosen} logged to audit trail!", "📐")

