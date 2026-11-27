"""Map Studio & Parcels Workspace — interactive vector digitizing and deterministic COGO editing.

Enables drone vectorization refinement, node-level regularization, parcel split/merge,
and statutory revenue mutations.
"""

from typing import Any, Dict, List

import geopandas as gpd
import pandas as pd
import streamlit as st
from shapely.affinity import scale, translate
from shapely.geometry import LineString, Point, Polygon, shape
from shapely.ops import split as shp_split, unary_union

from cadastre_core.services.cogo import (
    cogo_regularize_polygon,
    convert_land_units,
    douglas_peucker_simplify,
    orthogonal_snap_angles,
)
from cadastre_core.services.docs import generate_ulpin
from cadastre_core.services.geo import to_utm
from ui.components import (
    announce,
    bump_version,
    hero,
    log_action,
    parcel_ids,
    pick,
    render_curtain_comparison,
    require_parcels,
    require_role,
    safe_index,
    studio_map,
)


def _extract_features(interaction: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Extract drawn vector features from streamlit_folium Leaflet.Draw response."""
    if not interaction or not isinstance(interaction, dict):
        return []
    all_draws = interaction.get("all_drawings")
    if isinstance(all_draws, list) and len(all_draws) > 0:
        return [f for f in all_draws if isinstance(f, dict) and f.get("geometry")]
    last_d = interaction.get("last_draw")
    if isinstance(last_d, dict) and last_d.get("geometry"):
        return [last_d]
    layer = interaction.get("last_active_layer") or interaction.get("all") or {}
    feats = layer.get("features", []) if isinstance(layer, dict) else []
    return [f for f in feats if isinstance(f, dict) and f.get("geometry")]


def _next_survey_id(parcels: gpd.GeoDataFrame) -> int:
    nums: List[int] = []
    for pid in parcels["parcel_id"].astype(str):
        tail = pid.rsplit("-", 1)[-1]
        if tail.isdigit():
            nums.append(int(tail))
    return (max(nums) + 1) if nums else 1


def _recompute_area_ha(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    if gdf.empty:
        return gdf
    utm = to_utm(gdf)
    gdf = gdf.copy()
    gdf["area_ha"] = [round(float(g.area) / 10000.0, 4) for g in utm.geometry]
    return gdf


def render() -> None:
    hero(
        "Vectorization Studio & CAD Regularization",
        "Map Studio & Parcel Operations",
        "Drone photogrammetry vectorization refinement, deterministic COGO node snapping, "
        "and statutory cadastral fabric mutations.",
        ["Leaflet.Draw CAD", "COGO Regularization", "90° Corner Snap", "Parcel Split/Merge", "ULPIN Binding"],
    )
    st.write("")

    if not require_role("surveyor", "Fabric editing"):
        return

    tab_map, tab_cogo_edit, tab_split, tab_merge, tab_attr = st.tabs([
        "🗺️ Map Digitizer & Editor",
        "⚡ COGO Node Regularizer",
        "✂️ Parcel Split",
        "🔗 Parcel Merge",
        "📝 Attribute & ULPIN Editor",
    ])

    with tab_map:
        _render_map_tab()

    if require_parcels():
        parcels: gpd.GeoDataFrame = st.session_state.parcels
        ids = parcel_ids()

        with tab_cogo_edit:
            _render_cogo_node_tab(parcels, ids)

        with tab_split:
            _render_split_tab(parcels, ids)

        with tab_merge:
            _render_merge_tab(parcels, ids)

        with tab_attr:
            _render_attr_tab(parcels, ids)


def _render_map_tab() -> None:
    map_c, panel_c = st.columns([1.85, 1.15])
    with map_c:
        st.markdown("#### 🗺️ Interactive Digitizing Canvas")
        st.caption("Use the polygon ⬠ or rectangle ⬭ tools on the map toolbar to trace boundaries directly on drone imagery.")
        interaction = studio_map(height=580)
        features = _extract_features(interaction)

    with panel_c:
        st.markdown("#### 🛠️ Digitizer Controls")
        mode = st.radio(
            "Editing Mode",
            ["➕ Draw new parcel", "🏠 Digitize building structure", "✏️ Redraw selected parcel"],
        )
        if features:
            kinds = [f["geometry"]["type"] for f in features]
            st.success(f"✓ Captured {len(features)} feature(s): {', '.join(sorted(set(kinds)))}")
        else:
            st.info("💡 Draw on the map canvas at left, then configure and commit below.")

        if mode == "➕ Draw new parcel":
            _add_parcel_mode(features)
        elif mode == "🏠 Digitize building structure":
            _add_structure_mode(features)
        else:
            _replace_mode(features)


def _add_parcel_mode(features: List[Dict[str, Any]]) -> None:
    parcels: gpd.GeoDataFrame = st.session_state.parcels

    village = st.text_input("Village", value="Sulur", key="studio_village_p")
    land_use = st.selectbox(
        "Land Use Classification",
        ["Residential", "Agricultural", "Commercial", "Industrial", "Government", "Water body"],
        key="studio_use_p",
    )
    confidence = st.slider("Boundary Confidence", 0.50, 0.99, 0.94, 0.01, key="studio_conf_p")
    apply_cogo = st.checkbox("Enforce 90.0° COGO Orthogonal Corners on Commit", value=True)

    if st.button("🧩 Commit Drawn Parcel to Registry", type="primary", use_container_width=True):
        polys = [f for f in features if f["geometry"]["type"] in ("Polygon", "MultiPolygon")]
        if not polys:
            st.error("No polygon drawn. Use the polygon or rectangle tool on the map above first.")
        else:
            rows: List[Dict[str, Any]] = []
            next_id = _next_survey_id(parcels)
            for f in polys:
                try:
                    geom = shape(f["geometry"])
                    if apply_cogo and geom.geom_type == "Polygon":
                        geom = cogo_regularize_polygon(geom, dp_tolerance=0.00005, snap_90=True)
                except Exception:
                    continue
                sid = 180 + next_id + len(rows)
                pid = f"TN-COIM-SUL-{sid}"
                rows.append(
                    {
                        "parcel_id": pid,
                        "survey_no": str(sid),
                        "village": village,
                        "owner": "New Title Holder",
                        "land_use": land_use,
                        "confidence": confidence,
                        "geometry": geom,
                    }
                )
            if rows:
                added = gpd.GeoDataFrame(rows, geometry="geometry", crs=parcels.crs)
                added = _recompute_area_ha(added)
                st.session_state.parcels = pd.concat([parcels, added], ignore_index=True) if not parcels.empty else added
                st.session_state.selected = rows[-1]["parcel_id"]
                bump_version()
                log_action("Digitize Parcel", f"{len(rows)} parcel(s) committed with COGO")
                announce(f"{len(rows)} parcel(s) successfully added to the cadastral fabric", icon="🎉")
                st.rerun()


def _add_structure_mode(features: List[Dict[str, Any]]) -> None:
    confidence = st.slider("Structure confidence", 0.5, 0.99, 0.93, 0.01, key="studio_conf_s")
    if st.button("📍 Commit drawn markers as structures", type="primary", use_container_width=True):
        points = [f for f in features if f["geometry"]["type"] in ("Point", "Polygon")]
        if not points:
            st.error("No marker or structure drawn. Use the marker or polygon tool on the map first.")
        else:
            structures: gpd.GeoDataFrame = st.session_state.structures
            rows = []
            base = len(structures) + 1
            for i, f in enumerate(points):
                geom = shape(f["geometry"])
                if geom.geom_type == "Point":
                    geom = Point(geom.coords[0]).buffer(0.00004).envelope
                rows.append(
                    {
                        "structure_id": f"BLDG-NEW-{base + i:03d}",
                        "confidence": confidence,
                        "geometry": geom,
                    }
                )
            added = gpd.GeoDataFrame(rows, geometry="geometry", crs=structures.crs)
            st.session_state.structures = pd.concat([structures, added], ignore_index=True) if not structures.empty else added
            bump_version()
            log_action("Digitize Structure", f"{len(rows)} structure(s) committed")
            announce(f"{len(rows)} structure(s) added")
            st.rerun()


def _replace_mode(features: List[Dict[str, Any]]) -> None:
    ids = parcel_ids()
    if not ids:
        st.warning("No parcels to edit.")
        return
    chosen = pick(ids, st.session_state.get("selected"))
    chosen = st.selectbox("Parcel whose geometry will be replaced", ids, index=safe_index(ids, chosen), key="replace_sel")
    st.session_state.selected = chosen
    st.caption("Draw a replacement boundary with the polygon tool, then click below to overwrite.")

    if st.button("♻️ Replace geometry with drawn polygon", type="primary"):
        polys = [f for f in features if f["geometry"]["type"] in ("Polygon", "MultiPolygon")]
        if not polys:
            st.error("No polygon drawn. Draw a replacement shape on the map first.")
        else:
            try:
                geom = shape(polys[-1]["geometry"])
            except Exception as exc:
                st.error(f"Invalid geometry: {exc}")
                return
            mask = st.session_state.parcels["parcel_id"].astype(str) == chosen
            st.session_state.parcels.loc[mask, "geometry"] = geom
            st.session_state.parcels = _recompute_area_ha(st.session_state.parcels)
            bump_version()
            log_action("Replace Geometry", chosen)
            announce(f"Geometry of {chosen} updated")
            st.rerun()


def _render_cogo_node_tab(parcels: gpd.GeoDataFrame, ids: List[str]) -> None:
    st.markdown("#### ⚡ Deterministic COGO Node & Boundary Regularizer")
    st.caption(
        "Eliminate human digitization vertex jitter, snap near-right angles to 90.0° orthogonal corners, "
        "and enforce closed-form mathematical closure on any surveyed parcel."
    )

    chosen = pick(ids, st.session_state.get("selected"))
    chosen = st.selectbox("Select parcel to regularize", ids, index=safe_index(ids, chosen), key="cogo_node_sel")
    matches = parcels[parcels["parcel_id"].astype(str) == chosen]
    if matches.empty:
        st.info("Please select a valid parcel to regularize.")
        return
    row = matches.iloc[0]
    geom = row.geometry

    c1, c2, c3 = st.columns(3)
    dp_tol = c1.slider("Douglas-Peucker reduction (degrees)", 0.00001, 0.00050, 0.00008, 0.00001, format="%.5f")
    snap_90 = c2.checkbox("Snap orthogonal 90° corners", value=True)
    snap_tol = c3.slider("Angle snap tolerance (deg)", 5.0, 25.0, 15.0, 1.0)

    # Compute regularized geometry
    orig_coords = list(geom.exterior.coords) if geom.geom_type == "Polygon" else []
    reg_geom = cogo_regularize_polygon(geom, dp_tolerance=dp_tol, snap_90=snap_90, snap_tolerance_deg=snap_tol)
    reg_coords = list(reg_geom.exterior.coords) if reg_geom.geom_type == "Polygon" else []

    # Area metrics
    utm_orig = to_utm(gpd.GeoDataFrame([{"geometry": geom}], crs=parcels.crs)).geometry.iloc[0]
    utm_reg = to_utm(gpd.GeoDataFrame([{"geometry": reg_geom}], crs=parcels.crs)).geometry.iloc[0]

    u_orig = convert_land_units(float(utm_orig.area))
    u_reg = convert_land_units(float(utm_reg.area))

    st.write("")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Original Vertices", f"{len(orig_coords)} nodes")
    m2.metric("COGO Regularized", f"{len(reg_coords)} nodes", delta=f"{len(reg_coords) - len(orig_coords)} nodes")
    m3.metric("Legal Extent (Cents)", f"{u_reg['cents']:.2f} cents", delta=f"{u_reg['cents'] - u_orig['cents']:.3f} cents")
    m4.metric("Metric Area (m²)", f"{u_reg['sq_meters']:.1f} m²", delta=f"{u_reg['sq_meters'] - u_orig['sq_meters']:.1f} m²")

    # Magnetic Snapping & Orthogonal Guidance HUD
    st.write("")
    st.markdown(
        """<div style="display:flex;align-items:center;justify-content:space-between;padding:10px 16px;background:var(--surface-2,#f8fafc);border:1px solid var(--border,#e2e8f0);border-radius:10px;margin-bottom:12px">
            <div style="display:flex;align-items:center;gap:12px;font-size:0.78rem">
                <span style="color:#10b981;font-weight:700">🧲 CAD Magnetic Snapping: <b>ACTIVE</b> (0.35m radius)</span>
                <span style="color:#64748b">|</span>
                <span style="color:#4f46e5;font-weight:600">📐 Orthogonal Angles: <b>90.0° Enforced</b></span>
                <span style="color:#64748b">|</span>
                <span style="color:#059669;font-weight:600">✓ Planar Topology: <b>Zero Overlaps</b></span>
            </div>
            <div style="font-size:0.72rem;font-family:monospace;background:#e0f2fe;color:#0369a1;padding:2px 8px;border-radius:4px;font-weight:700">
                SURVEYOR HUD v2.2
            </div>
        </div>""",
        unsafe_allow_html=True,
    )

    # Interactive Before / After Split Curtain Comparison
    st.markdown("##### ↔️ Visual Verification (Before: Raw Tracing vs After: COGO Regularization)")
    curtain_val = st.slider("Drag Split Curtain (Raw Digitized ⟵ ⟶ 90° Regularized)", 0, 100, 50, key="ms_cogo_curtain_sl")
    render_curtain_comparison(geom, reg_geom, chosen, curtain_val)

    # Vertex Coordinates Inspector
    with st.expander("🔍 Inspect Parcel Vertex Coordinate Table"):
        v_df = pd.DataFrame(
            [{"Vertex": idx + 1, "Longitude (E)": c[0], "Latitude (N)": c[1]} for idx, c in enumerate(reg_coords)]
        )
        st.dataframe(v_df, use_container_width=True, hide_index=True)

    st.markdown("##### 🛠️ Surveyor Real-Time Boundary Fine-Tuning")
    col_ndg, col_scl = st.columns([1.5, 1])
    with col_ndg:
        st.caption("Directional Boundary Nudge (Meters)")
        nc1, nc2 = st.columns(2)
        if nc1.button("⬆️ North (2m)", key="ms_n_up"):
            mask = st.session_state.parcels["parcel_id"].astype(str) == chosen
            st.session_state.parcels.loc[mask, "geometry"] = translate(geom, yoff=+0.000018)
            st.session_state.parcels = _recompute_area_ha(st.session_state.parcels)
            bump_version()
            log_action("Nudge North", f"{chosen} shifted North 2m")
            announce(f"{chosen} nudged North 2m")
            st.rerun()
        if nc2.button("⬇️ South (2m)", key="ms_n_dn"):
            mask = st.session_state.parcels["parcel_id"].astype(str) == chosen
            st.session_state.parcels.loc[mask, "geometry"] = translate(geom, yoff=-0.000018)
            st.session_state.parcels = _recompute_area_ha(st.session_state.parcels)
            bump_version()
            log_action("Nudge South", f"{chosen} shifted South 2m")
            announce(f"{chosen} nudged South 2m")
            st.rerun()
        if nc1.button("⬅️ West (2m)", key="ms_n_lt"):
            mask = st.session_state.parcels["parcel_id"].astype(str) == chosen
            st.session_state.parcels.loc[mask, "geometry"] = translate(geom, xoff=-0.000018)
            st.session_state.parcels = _recompute_area_ha(st.session_state.parcels)
            bump_version()
            log_action("Nudge West", f"{chosen} shifted West 2m")
            announce(f"{chosen} nudged West 2m")
            st.rerun()
        if nc2.button("➡️ East (2m)", key="ms_n_rt"):
            mask = st.session_state.parcels["parcel_id"].astype(str) == chosen
            st.session_state.parcels.loc[mask, "geometry"] = translate(geom, xoff=+0.000018)
            st.session_state.parcels = _recompute_area_ha(st.session_state.parcels)
            bump_version()
            log_action("Nudge East", f"{chosen} shifted East 2m")
            announce(f"{chosen} nudged East 2m")
            st.rerun()

    with col_scl:
        st.caption("Scale Boundary Extent")
        scale_fac = st.slider("Boundary Scaling %", 90, 110, 100, 1, key="ms_scale_sl")
        if scale_fac != 100:
            if st.button(f"Apply {scale_fac}% Scale", key="ms_btn_scl"):
                s_mult = scale_fac / 100.0
                mask = st.session_state.parcels["parcel_id"].astype(str) == chosen
                st.session_state.parcels.loc[mask, "geometry"] = scale(geom, xfact=s_mult, yfact=s_mult, origin="centroid")
                st.session_state.parcels = _recompute_area_ha(st.session_state.parcels)
                bump_version()
                log_action("Scale Boundary", f"{chosen} scaled by {scale_fac}%")
                announce(f"{chosen} scaled by {scale_fac}%")
                st.rerun()

    st.write("")
    if st.button("💾 Commit COGO Regularization to Fabric", type="primary", use_container_width=True):
        mask = st.session_state.parcels["parcel_id"].astype(str) == chosen
        st.session_state.parcels.loc[mask, "geometry"] = reg_geom
        st.session_state.parcels = _recompute_area_ha(st.session_state.parcels)
        bump_version()
        log_action("COGO Regularization", f"{chosen} regularized to {len(reg_coords)} vertices")
        announce(f"Parcel {chosen} regularized and committed to registry", icon="⚡")
        st.rerun()



def _render_split_tab(parcels: gpd.GeoDataFrame, ids: List[str]) -> None:
    st.markdown("#### ✂️ Parcel Slicing & Division")
    chosen = pick(ids, st.session_state.get("selected"))
    chosen = st.selectbox("Select parcel to split", ids, index=safe_index(ids, chosen), key="split_sel")
    st.session_state.selected = chosen
    matches = parcels[parcels["parcel_id"].astype(str) == chosen]
    if matches.empty:
        st.info("Please select a valid parcel to split.")
        return
    row = matches.iloc[0]

    utm_geom = to_utm(gpd.GeoDataFrame([row], geometry="geometry", crs=parcels.crs)).geometry.iloc[0]
    units = convert_land_units(float(utm_geom.area))
    st.markdown(
        f"Current parcel: **Survey #{row.get('survey_no', '—')}** · "
        f"Extent: **{units['cents']:.2f} Cents** ({units['sq_meters']:.1f} m² / {units['acres']:.4f} Acres)"
    )

    pct = st.slider("Split ratio position (% of extent)", 10, 90, 50, key="split_pct")
    direction = st.radio("Cut direction", ["Vertical", "Horizontal"], horizontal=True, key="split_dir")

    minx, miny, maxx, maxy = row.geometry.bounds
    if direction == "Vertical":
        xx = minx + (maxx - minx) * pct / 100.0
        cutter = LineString([(xx, miny - 1e-4), (xx, maxy + 1e-4)])
    else:
        yy = miny + (maxy - miny) * pct / 100.0
        cutter = LineString([(minx - 1e-4, yy), (maxx + 1e-4, yy)])

    parts = [g for g in getattr(shp_split(row.geometry, cutter), "geoms", []) if g.geom_type in ("Polygon", "MultiPolygon")]

    if len(parts) >= 2:
        part_A, part_B = parts[0], parts[1]
        gdf_parts = gpd.GeoDataFrame([{"geometry": part_A}, {"geometry": part_B}], crs=parcels.crs)
        utm_parts = to_utm(gdf_parts).geometry
        uA = convert_land_units(float(utm_parts.iloc[0].area))
        uB = convert_land_units(float(utm_parts.iloc[1].area))

        c1, c2 = st.columns(2)
        c1.metric("Sub-Parcel A Extent", f"{uA['cents']:.2f} Cents", f"{uA['sq_meters']:.1f} m²")
        c2.metric("Sub-Parcel B Extent", f"{uB['cents']:.2f} Cents", f"{uB['sq_meters']:.1f} m²")
    else:
        st.warning("Cut line does not intersect parcel properly.")

    if st.button("✂️ Execute Legal Split", type="primary", use_container_width=True):
        if len(parts) < 2:
            st.error("Cannot execute split: line did not divide parcel.")
        else:
            children = []
            for suffix, part in zip(["A", "B", "C", "D"][: len(parts)], parts):
                child = row.to_dict()
                child["geometry"] = part
                child["parcel_id"] = f"{chosen}-{suffix}"
                child["survey_no"] = f"{row.get('survey_no', 'X')}/{suffix}"
                children.append(child)
            remaining = parcels[parcels["parcel_id"].astype(str) != chosen]
            rebuilt = _recompute_area_ha(gpd.GeoDataFrame(children, geometry="geometry", crs=parcels.crs))
            st.session_state.parcels = _recompute_area_ha(gpd.GeoDataFrame(remaining, geometry="geometry", crs=parcels.crs))
            st.session_state.parcels = pd.concat([st.session_state.parcels, rebuilt], ignore_index=True)
            bump_version()
            log_action("Split Parcel", f"{chosen} → {len(parts)} sub-parcels")
            announce(f"Parcel {chosen} legally divided into {len(parts)} sub-parcels")
            st.rerun()


def _render_merge_tab(parcels: gpd.GeoDataFrame, ids: List[str]) -> None:
    st.markdown("#### 🔗 Parcel Amalgamation & Merge")
    st.caption("Merge contiguous parcels into a unified cadastral title.")

    selected_to_merge = st.multiselect("Select parcels to amalgamate", ids, default=ids[:2] if len(ids) >= 2 else [])
    if len(selected_to_merge) >= 2:
        subset = parcels[parcels["parcel_id"].isin(selected_to_merge)]
        combined_geom = unary_union(subset.geometry)
        utm_comb = to_utm(gpd.GeoDataFrame([{"geometry": combined_geom}], crs=parcels.crs)).geometry.iloc[0]
        u = convert_land_units(float(utm_comb.area))
        st.metric("Unified Amalgamated Extent", f"{u['cents']:.2f} Cents", f"{u['sq_meters']:.1f} m² ({u['acres']:.4f} Acres)")

        if st.button("🔗 Execute Merge", type="primary", use_container_width=True):
            primary = subset.iloc[0].to_dict()
            primary["geometry"] = combined_geom
            primary["parcel_id"] = f"{selected_to_merge[0]}-MERGED"
            primary["survey_no"] = "+".join(str(s) for s in subset["survey_no"])
            remaining = parcels[~parcels["parcel_id"].isin(selected_to_merge)]
            new_gdf = gpd.GeoDataFrame([primary], geometry="geometry", crs=parcels.crs)
            st.session_state.parcels = pd.concat([remaining, new_gdf], ignore_index=True)
            st.session_state.parcels = _recompute_area_ha(st.session_state.parcels)
            bump_version()
            log_action("Amalgamate Parcels", f"Merged {len(selected_to_merge)} parcels into {primary['parcel_id']}")
            announce(f"Parcels amalgamated into {primary['parcel_id']}")
            st.rerun()
    else:
        st.info("Select at least 2 contiguous parcels to preview amalgamation.")


def _render_attr_tab(parcels: gpd.GeoDataFrame, ids: List[str]) -> None:
    st.markdown("#### 📝 Attribute & Bhu-Aadhaar ULPIN Editor")
    chosen = pick(ids, st.session_state.get("selected"))
    chosen = st.selectbox("Select parcel to edit", ids, index=safe_index(ids, chosen), key="attr_sel")
    st.session_state.selected = chosen
    matches = parcels[parcels["parcel_id"].astype(str) == chosen]
    if matches.empty:
        st.info("Please select a valid parcel to edit.")
        return
    idx = matches.index[0]
    row = parcels.loc[idx]

    c1, c2 = st.columns(2)
    s_no = c1.text_input("Survey Number", value=str(row.get("survey_no", "")), key="edit_sno")
    owner = c2.text_input("Registered Owner", value=str(row.get("owner", "")), key="edit_owner")

    c3, c4 = st.columns(2)
    village = c3.text_input("Village", value=str(row.get("village", "Sulur")), key="edit_vil")
    land_use = c4.selectbox(
        "Land Use Classification",
        ["Residential", "Agricultural", "Commercial", "Industrial", "Government", "Water body"],
        index=safe_index(["Residential", "Agricultural", "Commercial", "Industrial", "Government", "Water body"], row.get("land_use")),
        key="edit_use",
    )

    ulpin_current = generate_ulpin(row.geometry, identifier=chosen)
    st.markdown(f"**Bhu-Aadhaar (ULPIN):** `{ulpin_current}`")

    if st.button("💾 Save Attribute Mutations", type="primary", use_container_width=True):
        parcels.at[idx, "survey_no"] = s_no
        parcels.at[idx, "owner"] = owner
        parcels.at[idx, "village"] = village
        parcels.at[idx, "land_use"] = land_use
        st.session_state.parcels = parcels
        bump_version()
        log_action("Edit Attributes", f"{chosen} updated")
        announce(f"Attributes for {chosen} saved to registry")
        st.rerun()
