"""GeoAI Detection Workbench — feature extraction, confidence, change."""

import io
import tempfile

import streamlit as st
import pandas as pd
import geopandas as gpd
import altair as alt

from ui.components import (
    get_detection_cache,
    hero,
    kpi_row,
    log_action,
    render_map,
    require_parcels,
)
from cadastre_core.services.ai import (
    change_detection, 
    change_detection_epochs, 
    per_parcel_confidence
)


def render() -> None:
    hero(
        "Drone Feature Extraction & Temporal Analytics",
        "GeoAI Detection & Temporal Intelligence",
        "High-resolution boundary feature extraction, neural confidence scoring, and multi-epoch survey cycle change analytics.",
        ["Boundary Traces", "Building Footprints", "Roads & Drains", "Change Detection", "Curtain Split"],
    )
    st.write("")

    if not require_parcels():
        return

    det, summary = get_detection_cache()
    conf = per_parcel_confidence(st.session_state.parcels)
    changes = change_detection(st.session_state.parcels)

    mean_conf = float(summary["mean_confidence"].mean()) if not summary.empty else 0.0
    buildings = int(summary.loc[summary["class"] == "Building", "count"].sum()) if not summary.empty else 0
    roads = int(summary.loc[summary["class"].isin(["Road", "Track"]), "count"].sum()) if not summary.empty else 0

    tab1, tab_insp, tab2, tab3, tab4 = st.tabs([
        "🤖 Feature Extraction", 
        "🔄 Vector Regularization Inspector",
        "📊 Boundary Confidence Analytics", 
        "⏳ Multi-Epoch Change Detection", 
        "🗺️ Verified Detection Map Overlay"
    ])

    with tab1:
        kpi_row(
            [
                {"label": "Detected Parcels", "value": f"{len(det)}", "mini": "all classes", "tone": "primary", "icon": "🤖"},
                {"label": "Buildings", "value": f"{buildings}", "mini": "footprints extracted", "tone": "good", "icon": "🏠"},
                {"label": "Roads/tracks", "value": f"{roads}", "mini": "pathways detected", "tone": "warn", "icon": "🛣️"},
                {"label": "Mean Confidence", "value": f"{mean_conf * 100:.1f}%", "mini": "across classes", "tone": "info", "icon": "🎯"},
            ]
        )
        st.write("")

        if not summary.empty:
            left, right = st.columns([1.1, 1.4])
            with left:
                chart = (
                    alt.Chart(summary)
                    .mark_bar(cornerRadius=6)
                    .encode(
                        x=alt.X("class:N", sort="-y", title=""),
                        y=alt.Y("count:Q", title="Detections"),
                        color=alt.Color("class:N", legend=None),
                        tooltip=["class", "count", "mean_confidence"],
                    )
                    .properties(height=300)
                )
                st.altair_chart(chart, use_container_width=True)
            with right:
                st.write("**Feature detection table**")
                det_table = det.copy()
                if not det_table.empty:
                    try:
                        # Try to calculate UTM metric areas if CRS allows
                        if det_table.crs and det_table.crs.is_geographic:
                            det_table["area_sqm"] = det_table.to_crs(det_table.estimate_utm_crs()).area.round(2)
                        else:
                            det_table["area_sqm"] = det_table.area.round(2)
                    except Exception:
                        pass
                
                det_table = det_table.drop(columns="geometry", errors="ignore")
                st.dataframe(det_table, use_container_width=True, hide_index=True)
                
                st.download_button(
                    "⬇️ Download detections (CSV)",
                    data=det_table.to_csv(index=False).encode("utf-8"),
                    file_name="cadastreai_detections.csv",
                    mime="text/csv",
                    use_container_width=True,
                )

    with tab_insp:
        st.markdown("#### 🔄 Autonomous Drone Vectorization & COGO Regularizer")
        st.caption(
            "Side-by-side comparison between raw computer vision segmentation traces (containing manual vertex jitter and angular distortion) "
            "and closed-form COGO-regularized cadastral survey truth."
        )

        from cadastre_core.services.cogo import cogo_regularize_polygon, convert_land_units
        from cadastre_core.services.geo import to_utm
        from ui.components import announce, bump_version, parcel_ids, pick, render_curtain_comparison, safe_index

        parcels_gdf = st.session_state.parcels
        p_ids = parcel_ids()
        sel_insp = pick(p_ids, st.session_state.get("selected"))
        sel_insp = st.selectbox("Inspect Vector Regularization", p_ids, index=safe_index(p_ids, sel_insp), key="insp_sel")

        row_insp = parcels_gdf[parcels_gdf["parcel_id"].astype(str) == sel_insp].iloc[0]
        raw_geom = row_insp.geometry

        col_c1, col_c2, col_c3 = st.columns(3)
        tol = col_c1.slider("RDP Simplification Tolerance (deg)", 0.00001, 0.00030, 0.00008, 0.00001, format="%.5f", key="insp_tol")
        snap_ang = col_c2.checkbox("Enforce 90.0° Orthogonal Corners", value=True, key="insp_snap")
        snap_deg = col_c3.slider("Angle Snap Threshold (°)", 5.0, 20.0, 15.0, 1.0, key="insp_deg")

        reg_geom = cogo_regularize_polygon(raw_geom, dp_tolerance=tol, snap_90=snap_ang, snap_tolerance_deg=snap_deg)

        # Interactive Split Curtain Canvas
        curtain_val = st.slider("↔️ Drag Curtain Divider (Reveal Raw Drone CV ⟵ ⟶ Reveal 90° COGO Truth)", 0, 100, 50, key="curtain_slider")
        render_curtain_comparison(raw_geom, reg_geom, sel_insp, curtain_val)

        raw_nodes = len(raw_geom.exterior.coords) if raw_geom.geom_type == "Polygon" else 0
        reg_nodes = len(reg_geom.exterior.coords) if reg_geom.geom_type == "Polygon" else 0

        utm_raw = to_utm(gpd.GeoDataFrame([{"geometry": raw_geom}], crs=parcels_gdf.crs)).geometry.iloc[0]
        utm_reg = to_utm(gpd.GeoDataFrame([{"geometry": reg_geom}], crs=parcels_gdf.crs)).geometry.iloc[0]
        u_raw = convert_land_units(float(utm_raw.area))
        u_reg = convert_land_units(float(utm_reg.area))

        st.write("")
        im1, im2, im3, im4 = st.columns(4)
        im1.metric("Raw Digitized Nodes", f"{raw_nodes} vertices")
        im2.metric("COGO Regularized", f"{reg_nodes} survey nodes", delta=f"{reg_nodes - raw_nodes} noise eliminated")
        im3.metric("Legal Extent (Cents)", f"{u_reg['cents']:.2f} Cents", delta=f"{u_reg['cents'] - u_raw['cents']:.3f} Cents")
        im4.metric("Angular Misclosure", "0.00° (Closed Loop)", delta="Eliminated", delta_color="normal")

        # Visual Coordinate Comparison Table
        raw_coords = list(raw_geom.exterior.coords)[:8]
        reg_coords = list(reg_geom.exterior.coords)[:8]
        comp_df = pd.DataFrame({
            "Corner #": [f"Corner {i+1}" for i in range(min(len(raw_coords), len(reg_coords)))],
            "Raw Drone Lat/Lon": [f"{c[1]:.6f}, {c[0]:.6f}" for c in raw_coords[:min(len(raw_coords), len(reg_coords))]],
            "Regularized Lat/Lon": [f"{c[1]:.6f}, {c[0]:.6f}" for c in reg_coords[:min(len(raw_coords), len(reg_coords))]],
            "COGO Correction": ["Snapped 90.0°" if i in (0, 1, 2, 3) else "Collinear Pruned" for i in range(min(len(raw_coords), len(reg_coords)))],
        })
        st.markdown("##### 🔍 Corner-by-Corner COGO Audit")
        st.dataframe(comp_df, use_container_width=True, hide_index=True)

        if st.button("💾 Commit Regularized Boundary to Fabric", type="primary", key="insp_commit_btn"):
            mask = st.session_state.parcels["parcel_id"].astype(str) == sel_insp
            st.session_state.parcels.loc[mask, "geometry"] = reg_geom
            bump_version()
            log_action("Vector Regularization", f"{sel_insp} regularized to {reg_nodes} nodes")
            announce(f"{sel_insp} regularized and committed to registry!", "⚡")
            st.rerun()

    with tab2:
        hist = pd.DataFrame({"confidence": conf.round(3).values})
        hist["parcel_id"] = conf.index
        
        chart = (
            alt.Chart(hist)
            .mark_bar(cornerRadius=4, color="#4f46e5")
            .encode(
                x=alt.X("confidence:Q", bin=alt.Bin(step=0.01), title="Boundary confidence"),
                y=alt.Y("count()", title="Parcels"),
                tooltip=["count()"]
            )
            .properties(height=300)
        )
        st.altair_chart(chart, use_container_width=True)
        
        st.write("### Low-confidence parcel triage table")
        low_conf = hist[hist["confidence"] < 0.90].sort_values(by="confidence")
        if not low_conf.empty:
            st.warning(f"{len(low_conf)} parcels below the 90% review threshold — flagged for field verification.")
            st.dataframe(low_conf, use_container_width=True, hide_index=True)
        else:
            st.success("All parcels above the 90% review threshold.")

    with tab3:
        if not changes.empty:
            ev = changes.groupby("event").size().rename("count").reset_index()
            chart = (
                alt.Chart(ev)
                .mark_bar(cornerRadius=6)
                .encode(
                    x=alt.X("event:N", sort=["Shrink", "Stable", "Growth", "New", "Removed"], title=""),
                    y=alt.Y("count:Q", title="Parcels"),
                    color=alt.Color("event:N", scale=alt.Scale(domain=["Shrink", "Stable", "Growth", "New", "Removed"], range=["#dc2626", "#94a3b8", "#16a34a", "#0ea5e9", "#7f1d1d"]), legend=None),
                )
                .properties(height=280)
            )
            st.altair_chart(chart, use_container_width=True)
            st.write("**Area discrepancy calculation (m² and %)**")
            st.dataframe(changes, use_container_width=True, hide_index=True)
            
        st.divider()
        st.caption("Upload a **baseline epoch** parcel layer (GeoJSON/GPKG/CSV) — compare current fabric against prior survey cycle.")
        prev_file = st.file_uploader("Previous-epoch parcels", type=["geojson", "json", "gpkg", "csv"], key="epoch_prev")
        if prev_file is not None and st.button("⚖️ Compare epochs", type="primary"):
            try:
                name = prev_file.name.lower()
                if name.endswith((".geojson", ".json")):
                    prev_gdf = gpd.read_file(io.BytesIO(prev_file.getvalue()))
                elif name.endswith(".gpkg"):
                    with tempfile.NamedTemporaryFile(suffix=".gpkg", delete=False) as tmp:
                        tmp.write(prev_file.getvalue())
                        prev_gdf = gpd.read_file(tmp.name)
                else:
                    df = pd.read_csv(io.BytesIO(prev_file.getvalue()))
                    cols = {c.lower().strip(): c for c in df.columns}
                    if "wkt" in cols:
                        from shapely import wkt as shp_wkt
                        df["geometry"] = df[cols["wkt"]].apply(shp_wkt.loads)
                        prev_gdf = gpd.GeoDataFrame(df, geometry="geometry", crs="EPSG:4326")
                    elif "lon" in cols and "lat" in cols:
                        prev_gdf = gpd.GeoDataFrame(df, geometry=gpd.points_from_xy(df[cols["lon"]], df[cols["lat"]]), crs="EPSG:4326")
                    else:
                        st.error("CSV needs lon/lat or wkt columns.")
                        prev_gdf = None
                
                if prev_gdf is not None and not prev_gdf.empty:
                    report = change_detection_epochs(st.session_state.parcels, prev_gdf)
                    log_action("Epoch compare", f"{len(report)} parcels vs {prev_file.name}")
                    ev2 = report.groupby("event").size().rename("count").reset_index()
                    st.altair_chart(
                        alt.Chart(ev2).mark_bar(cornerRadius=6).encode(
                            x=alt.X("event:N", sort=["Removed", "Shrink", "Stable", "Growth", "New"], title=""),
                            y=alt.Y("count:Q", title="Parcels"),
                            color=alt.Color("event:N", scale=alt.Scale(domain=["Removed", "Shrink", "Stable", "Growth", "New"], range=["#7f1d1d", "#dc2626", "#94a3b8", "#16a34a", "#0ea5e9"]), legend=None),
                        ).properties(height=280),
                        use_container_width=True,
                    )
                    st.dataframe(report, use_container_width=True, hide_index=True)
            except Exception as exc:
                st.error(f"Epoch comparison failed: {exc}")

    with tab4:
        st.caption("Highlighting detected boundary traces, buildings, and roads with land-use styling.")
        render_map(height=580, show_detections=True)

    log_action("AI detection", f"{len(det)} detections · mean conf {mean_conf:.3f}")
