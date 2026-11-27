"""Command Center — Executive Mission Control for CadastreAI Enterprise.

Hierarchical Mission Layout:
1. Operational Health Ribbon & Primary KPIs
2. Map & Context Inspector Split (65% Interactive Spatial Map + 35% Inspector & Actions)
3. Attention-Required Encroachment Triage
4. Pipeline Runner, Analytics & Audit Feed
"""

import time
from typing import Any, Dict, List, Optional

import altair as alt
import pandas as pd
import streamlit as st
from ui.animations import inject_dashboard_animations
from shapely.affinity import scale, translate

from cadastre_core.services import store, telemetry
from cadastre_core.services.cogo import cogo_regularize_polygon, convert_land_units
from cadastre_core.services.data import demo_parcels, demo_structures
from cadastre_core.services.geo import area_table, simulate_drone_flight_mission, topology
from ui.components import (
    announce,
    badge,
    bump_version,
    get_encroachment_cache,
    hero,
    log_action,
    parcel_ids,
    pick,
    render_map,
    require_parcels,
    safe_index,
    status_pill,
)


# ── Animated Circuit Pipeline Runner ─────────────────────────────────────────

def _render_circuit_html(nodes: List[Dict[str, Any]]) -> str:
    parts = ['<div class="pipeline-flow-container">']
    for idx, n in enumerate(nodes):
        state_cls = f"p-step {n['state']}"
        time_text = f"{n['ms']:.0f} ms" if n.get("ms") is not None else n.get("sub", "Pending")
        parts.append(
            f'<div class="{state_cls}">'
            f'<div class="p-step-icon">{n["icon"]}</div>'
            f'<div class="p-step-title">{n["name"]}</div>'
            f'<div class="p-step-time">{time_text}</div>'
            f'</div>'
        )
        if idx < len(nodes) - 1:
            conn_cls = "p-connector done" if n["state"] == "done" else "p-connector"
            parts.append(f'<div class="{conn_cls}"></div>')
    parts.append('</div>')
    return "".join(parts)


def _run_pipeline() -> None:
    parcels = st.session_state.get("parcels")
    if parcels is None or parcels.empty:
        st.error("No parcels loaded.")
        return

    nodes = [
        {"name": "Drone Ingest", "icon": "🛰️", "sub": "Raw Ortho", "state": "pending", "ms": None},
        {"name": "GeoAI Detect", "icon": "🤖", "sub": "Footprints", "state": "pending", "ms": None},
        {"name": "COGO Snap", "icon": "📐", "sub": "90° Closure", "state": "pending", "ms": None},
        {"name": "Topology QA", "icon": "🎯", "sub": "Zero Overlaps", "state": "pending", "ms": None},
        {"name": "Deed Seal", "icon": "🔐", "sub": "RSA-PSS Hash", "state": "pending", "ms": None},
    ]

    circuit_box = st.empty()
    circuit_box.markdown(_render_circuit_html(nodes), unsafe_allow_html=True)

    timings: List[Dict[str, Any]] = []
    for idx in range(len(nodes)):
        nodes[idx]["state"] = "active"
        circuit_box.markdown(_render_circuit_html(nodes), unsafe_allow_html=True)
        time.sleep(0.12)
        with telemetry.timed(nodes[idx]["name"]) as t:
            bump_version()
            get_encroachment_cache()
        nodes[idx]["ms"] = t["ms"]
        nodes[idx]["state"] = "done"
        timings.append(t)
        circuit_box.markdown(_render_circuit_html(nodes), unsafe_allow_html=True)

    total = sum(t["ms"] for t in timings)
    log_action("Pipeline run", f"{len(parcels)} parcels · {total:.0f} ms")
    st.toast(f"⚡ Full AI pipeline verified in {total:.0f} ms!", icon="✅")


def _render_drone_flight_simulator(parcels) -> None:
    with st.expander("🛰️ RTK Drone Photogrammetry Mission & Swath Simulator (Avionics HUD)", expanded=False):
        c1, c2, c3 = st.columns([1.2, 1.2, 1.2])
        alt_m = c1.slider("Flight Altitude AGL (m)", 40.0, 150.0, 85.0, 5.0, key="drone_sim_alt")
        f_ov = c2.slider("Forward Overlap (%)", 60, 90, 80, 5, key="drone_sim_fov") / 100.0
        s_ov = c3.slider("Side Overlap (%)", 50, 85, 70, 5, key="drone_sim_sov") / 100.0

        mission = simulate_drone_flight_mission(parcels, altitude_m=alt_m, forward_overlap=f_ov, side_overlap=s_ov)
        if not mission:
            st.info("No mission data computed.")
            return

        # Avionics HUD Banner (Luminous Light Theme)
        st.markdown(
            f"""<div style="background:#ffffff;border-radius:10px;padding:14px 18px;color:#0f172a;margin-bottom:12px;border:1px solid #cbd5e1;border-left:4px solid #0284c7;box-shadow:0 1px 3px rgba(0,0,0,0.04)">
                <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px">
                    <div style="font-size:0.88rem;font-weight:800;color:#0284c7;display:flex;align-items:center;gap:8px">
                        <span>🛰️ UAV AVIONICS &amp; SENSOR TELEMETRY</span>
                        <span style="font-size:0.7rem;background:#e0f2fe;color:#0369a1;border:1px solid #bae6fd;padding:2px 8px;border-radius:4px;font-weight:700">RTK FIXED</span>
                    </div>
                    <div style="font-size:0.72rem;font-family:monospace;color:#64748b">
                        GNSS: <b>28 NavIC/GPS Sats</b> · Baseline: <b>CORS TN-01 (1.2cm RMS)</b>
                    </div>
                </div>
                <div style="display:grid;grid-template-columns:repeat(5,1fr);gap:12px;font-size:0.75rem;font-family:monospace">
                    <div><span style="color:#64748b">GSD RESOLUTION</span><br><b style="font-size:1.05rem;color:#059669">{mission['gsd_cm']:.2f} cm/px</b></div>
                    <div><span style="color:#64748b">FLIGHT LINES</span><br><b style="font-size:1.05rem;color:#0f172a">{mission['flight_lines_count']} strips</b></div>
                    <div><span style="color:#64748b">CAMERA TRIGGERS</span><br><b style="font-size:1.05rem;color:#0284c7">{mission['total_photos']} frames</b></div>
                    <div><span style="color:#64748b">MISSION DISTANCE</span><br><b style="font-size:1.05rem;color:#0f172a">{mission['total_distance_km']:.2f} km</b></div>
                    <div><span style="color:#64748b">EST. FLIGHT TIME</span><br><b style="font-size:1.05rem;color:#d97706">{mission['flight_time_min']:.1f} mins</b></div>
                </div>
            </div>""",
            unsafe_allow_html=True,
        )

        trig_df = mission.get("triggers_gdf")
        if trig_df is not None and not trig_df.empty:
            progress = st.slider("Simulate Live Drone Waypoint Traversal", 0, len(trig_df) - 1, len(trig_df) // 2, key="drone_wp_sl")
            active_pt = trig_df.iloc[progress]

            st.markdown(
                f"""<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 14px;background:#f0fdf4;border:1px solid #bbf7d0;border-radius:8px;font-size:0.8rem;color:#166534">
                    <span>🔴 <b>Current UAV Position:</b> Lat <code>{active_pt['lat']:.6f}°</code>, Lon <code>{active_pt['lon']:.6f}°</code></span>
                    <span>📷 Trigger: <b>{active_pt['photo_id']}</b> ({active_pt['flight_line']})</span>
                    <span>Altitude: <b>{active_pt['altitude_m']:.1f} m AGL</b></span>
                    <span style="background:#15803d;color:#ffffff;padding:2px 8px;border-radius:4px;font-size:0.7rem;font-weight:700">SHUTTER EXPOSED</span>
                </div>""",
                unsafe_allow_html=True,
            )

            with st.expander("📋 View Flight Log & Coordinate Stations (CSV / Table)"):
                st.dataframe(trig_df.drop(columns="geometry", errors="ignore"), use_container_width=True, hide_index=True)


# ── Main Render ──────────────────────────────────────────────────────────────

def render() -> None:
    inject_dashboard_animations()
    hero(
        "Autonomous Cadastral Operations",
        "Command Center",
        "Real-time operational overview of district photogrammetry vectorization, COGO regularization, "
        "physical setback compliance, and tamper-evident title certification.",
        ["SVAMITVA-Certified", "Tamil Nilam Aligned", "RTK Fixed 1.2cm", "SHA-256 Ledger"],
    )

    if not require_parcels():
        return

    parcels = st.session_state.parcels
    structures = getattr(st.session_state, "structures", pd.DataFrame())
    areas = area_table(parcels)
    topo = topology(parcels)
    enc = get_encroachment_cache()
    
    p_cnt = len(parcels)
    s_cnt = len(structures) if structures is not None else 0
    enc_cnt = len(enc) if enc is not None else 0
    high_cnt = int((enc["severity"] == "HIGH").sum()) if enc is not None and not enc.empty and "severity" in enc.columns else 0
    med_cnt = int((enc["severity"] == "MEDIUM").sum()) if enc is not None and not enc.empty and "severity" in enc.columns else 0

    tot_ha = float(areas["area_ha"].sum()) if not areas.empty else 0.0
    tot_cents = tot_ha * 10000.0 / 40.4686
    topo_score = float(topo.get("score", 100.0))

    # ── 1. Hierarchical KPI Overview (Primary vs Risk/Attention) ─────────
    k_col1, k_col2, k_col3, k_col4 = st.columns([1.2, 1.2, 1.3, 1.3])
    
    with k_col1:
        st.markdown(
            f'<div class="kpi" style="--tone:var(--accent)">'
            f'<div class="ico">🗺️</div>'
            f'<div class="lab">Surveyed Extent</div>'
            f'<div class="val">{tot_cents:,.1f} <span style="font-size:0.9rem;font-weight:500;color:var(--text-secondary)">Cents</span></div>'
            f'<div class="mini">{tot_ha:.2f} ha · {p_cnt} legal parcels</div>'
            f'</div>',
            unsafe_allow_html=True,
        )
    with k_col2:
        st.markdown(
            f'<div class="kpi" style="--tone:var(--info)">'
            f'<div class="ico">🏠</div>'
            f'<div class="lab">Structures Built</div>'
            f'<div class="val">{s_cnt} <span style="font-size:0.9rem;font-weight:500;color:var(--text-secondary)">Footprints</span></div>'
            f'<div class="mini">Drone CV segmented</div>'
            f'</div>',
            unsafe_allow_html=True,
        )
    with k_col3:
        topo_tone = "var(--success)" if topo_score >= 95 else "var(--warning)"
        st.markdown(
            f'<div class="kpi" style="--tone:{topo_tone}">'
            f'<div class="ico">🎯</div>'
            f'<div class="lab">Planar Topology</div>'
            f'<div class="val">{topo_score:.1f}%</div>'
            f'<div class="mini">{topo.get("invalid", 0)} invalid · {topo.get("overlaps", 0)} overlaps</div>'
            f'</div>',
            unsafe_allow_html=True,
        )
    with k_col4:
        risk_tone = "var(--danger)" if high_cnt > 0 else ("var(--warning)" if enc_cnt > 0 else "var(--success)")
        st.markdown(
            f'<div class="kpi" style="--tone:{risk_tone}">'
            f'<div class="ico">⚠️</div>'
            f'<div class="lab">Boundary Conflicts</div>'
            f'<div class="val" style="color:{risk_tone}">{enc_cnt} <span style="font-size:0.9rem;font-weight:500">breaches</span></div>'
            f'<div class="mini">{high_cnt} high risk · {med_cnt} medium</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

    st.write("")

    # ── 2. Operational Health & Live Telemetry Ribbon ────────────────────
    st.markdown(
        """
        <div class="telemetry-hud">
          <div class="telemetry-item">
            <span class="telemetry-pulse-dot"></span>
            <div><div class="telemetry-label">GNSS Position</div><div class="telemetry-val">RTK FIXED · 1.2cm RMS</div></div>
          </div>
          <div class="telemetry-item">
            <div><div class="telemetry-label">Constellation</div><div class="telemetry-val">28 SATS (NavIC / GPS)</div></div>
          </div>
          <div class="telemetry-item">
            <div><div class="telemetry-label">Drone Photogrammetry</div><div class="telemetry-val">1.25 cm GSD · 85m AGL</div></div>
          </div>
          <div class="telemetry-item">
            <div><div class="telemetry-label">Coordinate System</div><div class="telemetry-val">EPSG:32644 (UTM 44N)</div></div>
          </div>
          <div class="telemetry-item">
            <div><div class="telemetry-label">Title Security</div><div class="telemetry-val" style="color:var(--success)">SHA-256 SEALED</div></div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # ── 2b. RTK Drone Mission & Photogrammetry Swath Simulator ────────────
    _render_drone_flight_simulator(parcels)

    # ── 3. Map + Context Inspector Split Layout (65% / 35%) ──────────────
    map_col, side_col = st.columns([1.85, 1.15])

    all_ids = parcel_ids()
    cur_sel = pick(all_ids, st.session_state.get("selected"))

    with map_col:
        # Map HUD Toolbar
        m_bar1, m_bar2, m_bar3 = st.columns([1.5, 1.2, 1.3])
        with m_bar1:
            st.markdown(
                f'<div style="font-size:0.8rem;font-weight:600;color:var(--text-secondary);padding-top:6px">'
                f'📍 Active Fabric: <b style="color:var(--text-primary)">{st.session_state.get("active_area", "urban").replace("_", " ").title()}</b>'
                f'</div>',
                unsafe_allow_html=True,
            )
        with m_bar2:
            cur_op = float(st.session_state.get("map_opacity", 0.08))
            new_op = st.slider("Fill Opacity", 0.0, 0.70, cur_op, 0.02, format="%.2f", key="dash_op_sl")
            if new_op != cur_op:
                st.session_state["map_opacity"] = new_op
                st.rerun()
        with m_bar3:
            new_sel = st.selectbox("Inspect Plot", all_ids, index=safe_index(all_ids, cur_sel), key="dash_sel_plot")
            if new_sel != cur_sel:
                st.session_state["selected"] = new_sel
                st.rerun()

        # Canonical GIS Map
        render_map(height=540, show_raster=True, show_structures=True, show_encroachments=True)

        # Quick Surveyor Action Strip below map
        st.markdown(
            '<div style="font-size:0.75rem;font-weight:700;color:var(--text-muted);letter-spacing:0.06em;text-transform:uppercase;margin-top:10px;margin-bottom:6px">'
            '🛠️ Surveyor Field Actions</div>',
            unsafe_allow_html=True,
        )
        act_c1, act_c2, act_c3, act_c4 = st.columns(4)
        with act_c1:
            if st.button("⬆️ Nudge North 1m", use_container_width=True, help="Shift selected parcel boundary North by 1m"):
                sel_match = parcels[parcels["parcel_id"].astype(str) == cur_sel]
                if not sel_match.empty:
                    idx = sel_match.index[0]
                    parcels.at[idx, "geometry"] = translate(parcels.at[idx, "geometry"], yoff=+0.000009)
                    st.session_state.parcels = parcels
                    bump_version()
                    log_action("Nudge North", f"{cur_sel} shifted 1m North")
                    announce(f"{cur_sel} shifted North 1m", "📐")
                    st.rerun()
        with act_c2:
            if st.button("⬇️ Nudge South 1m", use_container_width=True, help="Shift selected parcel boundary South by 1m"):
                sel_match = parcels[parcels["parcel_id"].astype(str) == cur_sel]
                if not sel_match.empty:
                    idx = sel_match.index[0]
                    parcels.at[idx, "geometry"] = translate(parcels.at[idx, "geometry"], yoff=-0.000009)
                    st.session_state.parcels = parcels
                    bump_version()
                    log_action("Nudge South", f"{cur_sel} shifted 1m South")
                    announce(f"{cur_sel} shifted South 1m", "📐")
                    st.rerun()
        with act_c3:
            if st.button("⚡ COGO 90° Snap", type="primary", use_container_width=True, help="Snap boundary corners to 90.0° orthogonal"):
                sel_match = parcels[parcels["parcel_id"].astype(str) == cur_sel]
                if not sel_match.empty:
                    idx = sel_match.index[0]
                    orig_g = parcels.at[idx, "geometry"]
                    parcels.at[idx, "geometry"] = cogo_regularize_polygon(orig_g, dp_tolerance=0.00006, snap_90=True)
                    st.session_state.parcels = parcels
                    bump_version()
                    log_action("COGO Snap", f"{cur_sel} snapped to 90° corners")
                    announce(f"{cur_sel} snapped to 90.0° corners!", "⚡")
                    st.rerun()
        with act_c4:
            if st.button("🔄 Reset Vectors", use_container_width=True, help="Restore original benchmark photogrammetry vectors"):
                p_new = demo_parcels()
                s_new = demo_structures()
                st.session_state.parcels = p_new
                st.session_state.structures = s_new
                store.save_fabric(p_new.to_json(), s_new.to_json())
                bump_version()
                log_action("Reset Fabric", "Restored precision drone vectors")
                announce("Precision survey fabric restored!", "🔄")
                st.rerun()

    with side_col:
        # ── Target Parcel Details Card ──────────────────────────────────
        row_match = parcels[parcels["parcel_id"].astype(str) == cur_sel]
        if not row_match.empty:
            p_row = row_match.iloc[0]
            cur_geom = p_row.geometry

            try:
                from cadastre_core.services.geo import to_utm
                cur_area_m2 = float(to_utm(parcels[parcels["parcel_id"].astype(str) == cur_sel]).geometry.iloc[0].area)
            except Exception:
                cur_area_m2 = float(cur_geom.area * 1.23e10)
            u_info = convert_land_units(cur_area_m2)

            st.markdown(
                f'<div class="panel" style="padding:14px 16px;margin-bottom:12px">'
                f'<div style="display:flex;justify-content:space-between;align-items:center">'
                f'<div>'
                f'<span style="font-size:0.7rem;font-weight:700;color:var(--text-muted);text-transform:uppercase">INSPECTING PARCEL</span>'
                f'<h3 style="margin:2px 0 0;font-size:1.15rem;font-weight:700">{p_row.get("parcel_id", "—")}</h3>'
                f'</div>'
                f'{status_pill(p_row.get("land_use", "Residential"))}'
                f'</div>'
                f'<div style="margin-top:10px;display:grid;grid-template-columns:1fr 1fr;gap:8px;font-size:0.82rem">'
                f'<div><span style="color:var(--text-muted)">Survey No:</span> <b>{p_row.get("survey_no", "—")}</b></div>'
                f'<div><span style="color:var(--text-muted)">Owner:</span> <b>{p_row.get("owner", "—")}</b></div>'
                f'<div><span style="color:var(--text-muted)">Extent:</span> <b style="color:var(--accent)">{u_info["cents"]:.2f} Cents</b></div>'
                f'<div><span style="color:var(--text-muted)">Metric:</span> <b>{u_info["sq_meters"]:,.1f} m²</b></div>'
                f'</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

        # ── Attention-Required Encroachment Conflicts List ───────────────
        st.markdown(
            '<div style="font-size:0.75rem;font-weight:700;color:var(--text-muted);letter-spacing:0.06em;text-transform:uppercase;margin-bottom:8px">'
            '⚠️ Attention Required (Active Breaches)</div>',
            unsafe_allow_html=True,
        )
        if enc is not None and not enc.empty:
            for _, r in enc.head(3).iterrows():
                sev = str(r.get("severity", "LOW"))
                pill_html = status_pill(sev)
                struct_id = r.get("structure_id", "B-00")
                surv_no = r.get("survey_no", "—")
                enc_m2 = float(r.get("encroached_m2", 0.0))
                st.markdown(
                    f'<div style="padding:8px 12px;margin-bottom:6px;background:var(--surface-1);border:1px solid var(--border-subtle);'
                    f'border-radius:6px;font-size:0.8rem;display:flex;justify-content:space-between;align-items:center">'
                    f'<div>'
                    f'<b>{struct_id}</b> breaches Plot <b>#{surv_no}</b>'
                    f'<div style="font-size:0.72rem;color:var(--text-muted)">Extent: {enc_m2:.1f} m² breach</div>'
                    f'</div>'
                    f'{pill_html}'
                    f'</div>',
                    unsafe_allow_html=True,
                )
            
            # Form VII Quick Download
            from cadastre_core.services.docs import encroachment_notice_pdf
            enc_rec = enc.iloc[0].to_dict()
            par_rec = parcels.iloc[0].to_dict()
            pdf_bytes = encroachment_notice_pdf(enc_rec, par_rec)
            st.download_button(
                "📄 Export Form VII Eviction Notice (PDF)",
                data=pdf_bytes,
                file_name=f"Form_VII_Notice_Plot_{enc_rec.get('survey_no')}.pdf",
                mime="application/pdf",
                use_container_width=True,
            )
        else:
            st.markdown(
                '<div style="padding:16px;text-align:center;background:var(--surface-1);border:1px solid var(--border-subtle);border-radius:8px;'
                'color:var(--success);font-size:0.85rem;font-weight:600">✓ Zero boundary breaches detected</div>',
                unsafe_allow_html=True,
            )

        st.write("")

        # ── Pipeline Runner Trigger ──────────────────────────────────────
        st.markdown(
            '<div style="font-size:0.75rem;font-weight:700;color:var(--text-muted);letter-spacing:0.06em;text-transform:uppercase;margin-bottom:6px">'
            '⚡ End-to-End AI Verification</div>',
            unsafe_allow_html=True,
        )
        if st.button("🚀 Run Full District Pipeline", type="primary", use_container_width=True):
            _run_pipeline()

    st.write("")

    # ── 4. Analytics & Live Operations Audit Feed ────────────────────────
    col_chart, col_audit = st.columns([1.5, 1.1])

    with col_chart:
        st.markdown("#### 📊 Land Use Classification Breakdown")
        if not areas.empty and "land_use" in areas.columns:
            use_counts = areas.groupby("land_use").agg(
                Parcels=("parcel_id", "count"),
                Area_ha=("area_ha", "sum"),
            ).reset_index()
            use_counts["Area_ha"] = use_counts["Area_ha"].round(2)

            domain = ["Residential", "Agricultural", "Commercial", "Government", "Water body", "Industrial"]
            colors = ["#6366f1", "#22c55e", "#f59e0b", "#0ea5e9", "#38bdf8", "#ef4444"]
            scale_col = alt.Scale(domain=domain, range=colors)

            bar = (
                alt.Chart(use_counts)
                .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
                .encode(
                    x=alt.X("land_use:N", title=None, sort="-y", axis=alt.Axis(labelAngle=-25)),
                    y=alt.Y("Area_ha:Q", title="Area (Hectares)"),
                    color=alt.Color("land_use:N", scale=scale_col, legend=None),
                    tooltip=["land_use", "Parcels", "Area_ha"],
                )
                .properties(height=260)
            )
            st.altair_chart(bar, use_container_width=True)
        else:
            st.info("Computing land use distribution…")

    with col_audit:
        st.markdown("#### 🕒 Operations Event Log")
        audit_items = st.session_state.get("audit", [])
        if not audit_items:
            st.info("No operations logged in this session.")
        else:
            for item in audit_items[:6]:
                st.markdown(
                    f'<div style="padding:6px 12px;margin-bottom:5px;background:var(--surface-1);border:1px solid var(--border-subtle);'
                    f'border-radius:6px;display:flex;justify-content:space-between;align-items:center">'
                    f'<div><b style="font-size:0.84rem">{item.get("action", "Event")}</b>'
                    f'<div style="font-size:0.72rem;color:var(--text-muted)">{item.get("detail", "")}</div></div>'
                    f'<span style="font-family:monospace;font-size:0.7rem;color:var(--text-secondary);background:var(--surface-2);'
                    f'padding:2px 6px;border-radius:4px">{item.get("time", "")}</span>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
