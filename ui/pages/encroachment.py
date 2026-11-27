"""Encroachment Intelligence — conflict detection, triage and dispatch."""

import streamlit as st

from ui.components import (
    announce,
    bump_version,
    get_encroachment_cache,
    hero,
    kpi_row,
    log_action,
    render_map,
    require_parcels,
)


def render() -> None:
    from cadastre_core.services.docs import encroachment_csv

    hero(
        "Physical boundary intelligence",
        "Encroachment Intelligence",
        "Structures crossing parcel boundaries, measured in true square metres and triaged into "
        "actionable severities. Dispatch high-risk conflicts straight to the officer review queue.",
        ["True m² metrics", "Severity triage", "Officer dispatch", "CSV reporting"],
    )
    st.write("")

    if not require_parcels():
        return

    if st.button("♻️ Re-run conflict detection", use_container_width=True):
        bump_version()
        st.rerun()

    enc = get_encroachment_cache()
    counts = enc["severity"].value_counts() if not enc.empty else {}
    high = int(counts.get("HIGH", 0))
    medium = int(counts.get("MEDIUM", 0))
    low = int(counts.get("LOW", 0))
    worst = float(enc["encroached_m2"].max()) if not enc.empty else 0.0

    kpi_row(
        [
            {"label": "High risk", "value": high, "mini": "≥15% outside or ≥25 m²", "tone": "danger" if high else "good", "icon": "🚨"},
            {"label": "Medium risk", "value": medium, "mini": "≥2% outside or ≥2 m²", "tone": "warn" if medium else "good", "icon": "⚠️"},
            {"label": "Low risk", "value": low, "mini": "marginal overlaps", "tone": "info", "icon": "🔎"},
            {"label": "Total conflicts", "value": len(enc), "mini": "structure × parcel pairs", "tone": "primary", "icon": "🔥"},
            {"label": "Worst encroachment", "value": f"{worst:.1f} m²", "mini": "single conflict", "tone": "danger" if worst > 25 else "good", "icon": "📏"},
        ]
    )
    st.write("")

    if enc.empty:
        st.success("No physical boundary conflicts detected in the current fabric.")
        render_map(height=500)
        return

    severity = st.selectbox("Filter severity", ["ALL", "HIGH", "MEDIUM", "LOW"], index=0)
    view = enc if severity == "ALL" else enc[enc["severity"] == severity]
    st.dataframe(view.drop(columns="geometry"), use_container_width=True, hide_index=True)

    st.download_button(
        "⬇️ Download conflict report (CSV)",
        data=encroachment_csv(enc),
        file_name="cadastreai_encroachment_report.csv",
        mime="text/csv",
    )

    st.markdown("#### 📮 Dispatch to officer review queue")
    options = [f"{r.structure_id} × {r.survey_no} · {r.encroached_m2} m² ({r.severity})" for r in view.itertuples()]
    queue = st.session_state.setdefault("review_queue", [])
    if options:
        chosen = st.selectbox("Conflict", options)
        cpos = safe_pos(options, chosen)
        record = view.iloc[cpos]
        if st.button("🚀 Dispatch case", type="primary"):
            from cadastre_core.services import store

            queue = [
                {
                    "case_id": f"ENC-{len(queue) + 1:04d}",
                    "survey_no": str(record["survey_no"]),
                    "issue": f"{record['structure_id']} encroachment",
                    "area_m2": float(record["encroached_m2"]),
                    "priority": str(record["severity"]),
                    "status": "Awaiting officer",
                    "created": store.utc_now_iso(),
                }
            ] + queue
            store.replace_queue(queue)
            log_action("Dispatch case", f"{record['structure_id']} × {record['survey_no']}")
            announce("Case dispatched to the officer queue", "🚀")
            st.success(f"Case dispatched — {len(queue)} items now in the officer queue.")

    st.markdown("#### 🛰️ Conflict map")
    st.caption("Red overlays mark encroaching structures — HIGH cases are statutory priorities.")
    render_map(height=520)


def safe_pos(options, value):
    try:
        return options.index(value)
    except (ValueError, TypeError):
        return 0
