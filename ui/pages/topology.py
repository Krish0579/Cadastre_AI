"""Topology & Compliance — spatial integrity QA, setbacks, and encroachment intelligence."""

import streamlit as st
from ui.animations import inject_topology_animations

from ui.components import (
    announce,
    badge,
    bump_version,
    get_encroachment_cache,
    hero,
    kpi_row,
    log_action,
    render_map,
    require_parcels,
)


def render() -> None:
    inject_topology_animations()
    from cadastre_core.services.geo import area_table, dissolve_slivers, regularize, topology
    from cadastre_core.services.rules import DEFAULT_SETBACKS, geod_areas, setback_analysis, validate_parcels

    hero(
        "Spatial integrity & governance",
        "Topology & Compliance Engine",
        "Comprehensive cadastral quality assurance: spatial-index topology QA, statutory setback buffer compliance, "
        "physical encroachment intelligence with true metric measurements, and WGS84 geodesic cross-validation.",
        ["Spatial QA", "Auto-repair", "Setback corridors", "Encroachment triage", "Geodesy truth"],
    )
    st.write("")

    if not require_parcels():
        return

    report = topology(st.session_state.parcels)
    score = float(report["score"])
    tone = "good" if score >= 95 else ("warn" if score >= 80 else "danger")
    status = "PASS" if score >= 95 else ("REVIEW" if score >= 80 else "FAIL")

    kpi_row(
        [
            {"label": "Features", "value": report["features"], "mini": "parcels in fabric", "tone": "primary", "icon": "🗺️"},
            {"label": "Invalid", "value": report["invalid"], "mini": "repaired on save", "tone": "good" if not report["invalid"] else "danger", "icon": "🩺"},
            {"label": "Overlaps", "value": report["overlaps"], "mini": f"{report['overlap_area_m2']} m² total", "tone": "good" if not report["overlaps"] else "warn", "icon": "🔗"},
            {"label": "Gaps", "value": report["gaps"], "mini": f"{report['gap_area_m2']} m² inside hull", "tone": "good" if not report["gaps"] else "warn", "icon": "🕳️"},
            {"label": "Duplicates", "value": report["duplicates"], "mini": "identical geometries", "tone": "good" if not report["duplicates"] else "warn", "icon": "👯"},
            {"label": "QA Score", "value": f"{score:.1f}%", "mini": status, "tone": tone, "icon": "🎯"},
        ]
    )
    st.write("")
    st.markdown(f"**Overall Fabric Health:** {badge(status, tone)} &nbsp; {'Fabric is topologically clean and certified.' if status == 'PASS' else 'Fabric contains topological anomalies — execute automated repair below.'}", unsafe_allow_html=True)
    st.progress(score / 100.0)
    st.write("")

    tab_qa, tab_setback, tab_enc, tab_geod = st.tabs([
        "🧪 Topology QA & Repair",
        "📏 Setback Compliance",
        "🔥 Encroachment Intelligence",
        "🌍 Geodesic Truth & Rules",
    ])

    areas = area_table(st.session_state.parcels)

    # -----------------------------------------------------------------------
    # Tab 1: Topology QA & Auto-Repair
    # -----------------------------------------------------------------------
    with tab_qa:
        c_act1, c_act2 = st.columns([1.5, 1])
        with c_act1:
            if st.button("🛠️ Auto-repair invalid geometries & slivers", type="primary", use_container_width=True):
                st.session_state.parcels = dissolve_slivers(regularize(st.session_state.parcels))
                if st.session_state.structures is not None and not st.session_state.structures.empty:
                    st.session_state.structures = regularize(st.session_state.structures)
                bump_version()
                new_topo = topology(st.session_state.parcels)
                log_action("Topology repair", f"score {new_topo['score']}%")
                announce("Fabric regularized and repaired", "🛠️")
                st.success(f"Automated repair pass complete. New QA Score: {new_topo['score']:.1f}%")
                st.rerun()

        with c_act2:
            st.download_button(
                "⬇️ Download measured areas (CSV)",
                data=areas.to_csv(index=False).encode("utf-8"),
                file_name="cadastreai_measured_areas.csv",
                mime="text/csv",
                use_container_width=True,
            )

        st.markdown("#### 📐 Metric parcel register (UTM Zone metric)")
        st.dataframe(areas, use_container_width=True, hide_index=True)

        st.markdown("#### 🛰️ Topologically verified fabric map")
        render_map(height=480)

    # -----------------------------------------------------------------------
    # Tab 2: Setback Compliance
    # -----------------------------------------------------------------------
    with tab_setback:
        st.markdown("#### 📏 Land-use setback clearance standards")
        st.caption("Configurable statutory minimum building setback corridors from boundary edges (metres).")
        
        c1, c2, c3 = st.columns(3)
        sb_res = c1.number_input("Residential setback (m)", min_value=0.5, value=float(DEFAULT_SETBACKS.get("Residential", 1.5)), step=0.5)
        sb_agr = c2.number_input("Agricultural setback (m)", min_value=0.5, value=float(DEFAULT_SETBACKS.get("Agricultural", 3.0)), step=0.5)
        sb_com = c3.number_input("Commercial setback (m)", min_value=0.5, value=float(DEFAULT_SETBACKS.get("Commercial", 2.0)), step=0.5)
        
        c4, c5, c6 = st.columns(3)
        sb_ind = c4.number_input("Industrial setback (m)", min_value=0.5, value=float(DEFAULT_SETBACKS.get("Industrial", 5.0)), step=0.5)
        sb_gov = c5.number_input("Government setback (m)", min_value=0.5, value=float(DEFAULT_SETBACKS.get("Government", 2.0)), step=0.5)
        sb_wat = c6.number_input("Water body buffer (m)", min_value=0.5, value=float(DEFAULT_SETBACKS.get("Water body", 6.0)), step=0.5)

        setbacks = {
            "Residential": sb_res,
            "Agricultural": sb_agr,
            "Commercial": sb_com,
            "Industrial": sb_ind,
            "Government": sb_gov,
            "Water body": sb_wat,
        }

        if st.session_state.structures is not None and not st.session_state.structures.empty:
            violations = setback_analysis(st.session_state.parcels, st.session_state.structures, setbacks)
            viol_count = int((violations["status"] == "VIOLATION").sum()) if not violations.empty and "status" in violations.columns else 0
            
            st.write("")
            if viol_count > 0:
                st.warning(f"⚠️ Detected **{viol_count}** structure(s) violating statutory setback corridors.")
                st.dataframe(
                    violations[["structure_id", "parcel_id", "survey_no", "owner", "land_use", "setback_m", "violation_m", "violation_area_m2", "status"]],
                    use_container_width=True,
                    hide_index=True,
                )
                
                viol_rows = violations[violations["status"] == "VIOLATION"]
                if not viol_rows.empty:
                    worst_row = viol_rows.iloc[0]
                    if st.button("🚀 Dispatch worst setback violation to review queue", type="primary"):
                        item = {
                            "case_id": f"SET-{len(st.session_state.get('review_queue') or []) + 1:04d}",
                            "survey_no": str(worst_row["survey_no"]),
                            "issue": f"{worst_row['structure_id']} setback violation ({worst_row['violation_m']} m into {worst_row['land_use']} corridor)",
                            "area_m2": float(worst_row.get("violation_area_m2", 0.0)),
                            "priority": "MEDIUM",
                            "status": "Awaiting officer",
                        }
                        queue = st.session_state.get("review_queue") or []
                        merged_queue = [item] + queue
                        st.session_state["review_queue"] = merged_queue
                        from cadastre_core.services import store
                        store.replace_queue(merged_queue)
                        log_action("Dispatch setback case", item["case_id"])
                        announce(f"Case {item['case_id']} dispatched to officer queue", "📮")
                        st.success(f"Dispatched case {item['case_id']}.")
            else:
                st.success("✅ All structures maintain full clearance within statutory setback buffers.")
        else:
            st.info("No structure footprints loaded. Ingest building structures to evaluate setback compliance.")

    # -----------------------------------------------------------------------
    # Tab 3: Encroachment Intelligence
    # -----------------------------------------------------------------------
    with tab_enc:
        from cadastre_core.services.docs import encroachment_csv

        enc = get_encroachment_cache()
        if enc is not None and not enc.empty:
            high = int((enc["severity"] == "HIGH").sum()) if "severity" in enc.columns else 0
            med = int((enc["severity"] == "MEDIUM").sum()) if "severity" in enc.columns else 0
            low = int((enc["severity"] == "LOW").sum()) if "severity" in enc.columns else 0

            kpi_row(
                [
                    {"label": "Total conflicts", "value": len(enc), "mini": "boundary intersections", "tone": "danger" if len(enc) else "good", "icon": "⚠️"},
                    {"label": "High severity", "value": high, "mini": ">=15% or >=25 m²", "tone": "danger" if high else "good", "icon": "🚨"},
                    {"label": "Medium severity", "value": med, "mini": ">=2% or >=2 m²", "tone": "warn" if med else "good", "icon": "🟡"},
                    {"label": "Low severity", "value": low, "mini": "<2% minimal drift", "tone": "primary", "icon": "🟢"},
                ]
            )
            st.write("")

            c_flt, c_exp = st.columns([2, 1])
            with c_flt:
                sev_filter = st.selectbox("Filter by severity tier", ["All conflicts", "HIGH only", "MEDIUM only", "LOW only"])
            with c_exp:
                st.download_button(
                    "⬇️ Export encroachment report (CSV)",
                    data=encroachment_csv(enc),
                    file_name="cadastreai_encroachments.csv",
                    mime="text/csv",
                    use_container_width=True,
                )

            filtered = enc
            if sev_filter == "HIGH only":
                filtered = enc[enc["severity"] == "HIGH"]
            elif sev_filter == "MEDIUM only":
                filtered = enc[enc["severity"] == "MEDIUM"]
            elif sev_filter == "LOW only":
                filtered = enc[enc["severity"] == "LOW"]

            display_cols = [c for c in ["structure_id", "parcel_id", "survey_no", "owner", "structure_area_m2", "encroached_m2", "encroach_pct", "severity", "confidence"] if c in filtered.columns]
            st.dataframe(filtered[display_cols], use_container_width=True, hide_index=True)

            if not filtered.empty:
                st.markdown("#### 🎯 Inspect & Dispatch Conflict")
                options = [f"{row['structure_id']} on {row['parcel_id']} ({row['severity']} · {row['encroached_m2']:.1f} m²)" for _, row in filtered.iterrows()]
                selected_idx = st.selectbox("Select conflict to triage", range(len(options)), format_func=lambda i: options[i])
                selected_row = filtered.iloc[selected_idx]

                c_info, c_disp = st.columns([1.6, 1.4])
                with c_info:
                    sev = selected_row['severity']
                    sev_tone = 'danger' if sev == 'HIGH' else ('warn' if sev == 'MEDIUM' else 'good')
                    st.markdown(
                        f'<div class="panel" style="padding:14px 16px">'
                        f'<div style="font-size:0.72rem;font-weight:700;color:var(--text-muted);text-transform:uppercase;margin-bottom:6px">Triage Assessment</div>'
                        f'<div style="font-size:0.86rem;line-height:1.6">'
                        f'• <b>Violation Type:</b> Physical Boundary Encroachment<br>'
                        f'• <b>Location:</b> Structure <code>{selected_row["structure_id"]}</code> on Plot <b>#{selected_row["survey_no"]}</b> ({selected_row["parcel_id"]})<br>'
                        f'• <b>Recorded Owner:</b> {selected_row.get("owner", "—")}<br>'
                        f'• <b>Breach Severity:</b> {badge(sev, sev_tone)} &nbsp; <b>{selected_row["encroached_m2"]:.2f} m²</b> ({selected_row["encroach_pct"]:.1f}% of footprint)'
                        f'</div></div>',
                        unsafe_allow_html=True,
                    )
                with c_disp:
                    from cadastre_core.services.docs import encroachment_notice_pdf
                    v_name = str(selected_row.get("village") or st.session_state.get("active_area", "vadapalani_urban").replace("_", " ").title())
                    pdf_notice = encroachment_notice_pdf(
                        selected_row.to_dict(),
                        {"survey_no": selected_row.get("survey_no"), "owner": selected_row.get("owner"), "village": v_name},
                    )
                    st.download_button(
                        "📄 Issue Statutory Eviction Notice (PDF)",
                        data=pdf_notice,
                        file_name=f"Statutory_Eviction_Notice_{selected_row['structure_id']}.pdf",
                        mime="application/pdf",
                        type="primary",
                        use_container_width=True,
                    )
                    st.write("")
                    if st.button("🚀 Dispatch selected case to officer queue", use_container_width=True):
                        item = {
                            "case_id": f"ENC-{len(st.session_state.get('review_queue') or []) + 1:04d}",
                            "survey_no": str(selected_row["survey_no"]),
                            "issue": f"{selected_row['structure_id']} encroachment ({selected_row['encroached_m2']:.1f} m², {selected_row['encroach_pct']:.0f}%)",
                            "area_m2": float(selected_row["encroached_m2"]),
                            "priority": selected_row["severity"],
                            "status": "Awaiting officer",
                        }
                        queue = st.session_state.get("review_queue") or []
                        merged_queue = [item] + queue
                        st.session_state["review_queue"] = merged_queue
                        from cadastre_core.services import store
                        store.replace_queue(merged_queue)
                        log_action("Dispatch encroachment", item["case_id"])
                        announce(f"Case {item['case_id']} dispatched", "🚀")
                        st.success(f"Case {item['case_id']} sent to officer console.")
        else:
            st.success("✅ Zero physical boundary encroachments detected.")

    # -----------------------------------------------------------------------
    # Tab 4: Geodesic Truth & Rules
    # -----------------------------------------------------------------------
    with tab_geod:
        st.markdown("#### 🧾 Configurable statutory parcel rule packs")
        c1, c2, c3 = st.columns(3)
        min_area = c1.number_input("Minimum parcel area threshold (m²)", min_value=1.0, value=50.0, step=10.0)
        allow_multi = c2.checkbox("Allow multi-polygon geometries", value=False)
        max_vert = c3.number_input("Maximum vertex budget per parcel", min_value=4, value=200, step=10)
        
        pack = validate_parcels(st.session_state.parcels, float(min_area), bool(allow_multi), int(max_vert))
        if pack.empty:
            st.success("✅ All active parcels pass the configured statutory rule pack.")
        else:
            st.warning(f"⚠️ {len(pack)} parcel rule violation(s) detected:")
            st.dataframe(pack, use_container_width=True, hide_index=True)

        st.markdown("#### 🌍 WGS84 Ellipsoidal Geodesy vs Planar UTM Cross-Check")
        merged = areas.merge(geod_areas(st.session_state.parcels), on="parcel_id", how="inner")
        if not merged.empty:
            merged["delta_pct"] = ((merged["geod_area_m2"] - merged["area_m2"]) / merged["area_m2"] * 100.0).round(4)
            max_div = merged["delta_pct"].abs().max()
            st.caption(f"Maximum UTM planar vs WGS84 ellipsoidal divergence across fabric: **{max_div:.4f}%** (statutory tolerance: < 1.0%)")
            st.dataframe(merged[["parcel_id", "survey_no", "owner", "area_m2", "geod_area_m2", "delta_pct"]], use_container_width=True, hide_index=True)

