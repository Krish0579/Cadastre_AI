"""Compliance & Setbacks — statutory rules engine with editable parameters."""

from typing import Dict

import pandas as pd
import streamlit as st

from ui.components import (
    announce,
    badge,
    get_encroachment_cache,
    hero,
    kpi_row,
    log_action,
    map_view,
    require_parcels,
    require_role,
)
from folium import GeoJson


def render() -> None:
    from cadastre_core.services import rules as R

    hero(
        "Statutory compliance intelligence",
        "Compliance & Setbacks",
        "Structures fully inside a parcel can still violate statutory setback corridors. The rules engine "
        "measures boundary clearance per land use, checks configurable topology rule packs, and "
        "cross-validates UTM areas against WGS84 ellipsoidal truth.",
        ["Setback corridors", "Rule packs", "Ellipsoidal check", "Editable rules"],
    )
    st.write("")

    if not require_parcels():
        return

    st.markdown("#### 📏 Setback rules (metres)")
    setbacks: Dict[str, float] = st.session_state.setdefault("setback_rules", dict(R.DEFAULT_SETBACKS))
    editor = st.columns(len(setbacks))
    for col, (use, value) in zip(editor, setbacks.items()):
        setbacks[use] = col.number_input(use, min_value=0.0, max_value=20.0, value=float(value), step=0.5, key=f"sb_{use}")
    st.write("")

    report = R.setback_analysis(st.session_state.parcels, st.session_state.structures, setbacks)
    violations = report[report["status"] == "VIOLATION"] if not report.empty else report
    worst = float(violations["violation_m"].max()) if not violations.empty else 0.0

    enc = get_encroachment_cache()
    kpi_row(
        [
            {"label": "Setback violations", "value": len(violations), "mini": f"of {len(report)} structures checked", "tone": "danger" if len(violations) else "good", "icon": "🚧"},
            {"label": "Deepest incursion", "value": f"{worst:.2f} m", "mini": "into protected corridor", "tone": "warn" if worst > 0 else "good", "icon": "📐"},
            {"label": "Boundary conflicts", "value": len(enc), "mini": "from encroachment engine", "tone": "danger" if len(enc) else "good", "icon": "🔥"},
            {"label": "Structures compliant", "value": len(report) - len(violations), "mini": "within corridors", "tone": "good", "icon": "✅"},
        ]
    )
    st.write("")

    tab1, tab2, tab3 = st.tabs(["🚧 Setback report", "🧾 Topology rule pack", "🌍 Geodesy cross-check"])

    with tab1:
        if report.empty:
            st.info("No structures inside parcels to check.")
        elif violations.empty:
            st.success("All structures respect their land-use setback corridors.")
            st.dataframe(report.drop(columns="geometry"), use_container_width=True, hide_index=True)
        else:
            st.dataframe(report.drop(columns="geometry"), use_container_width=True, hide_index=True)
            st.download_button(
                "⬇️ Download compliance report (CSV)",
                data=report.drop(columns="geometry").to_csv(index=False).encode("utf-8"),
                file_name="cadastreai_compliance_report.csv",
                mime="text/csv",
            )

    with tab2:
        c1, c2, c3 = st.columns(3)
        min_area = c1.number_input("Minimum parcel area (m²)", min_value=1.0, value=500.0, step=50.0)
        allow_multi = c2.checkbox("Allow multi-part parcels", value=False)
        max_vertices = c3.number_input("Vertex budget per parcel", min_value=4, value=200, step=10)
        pack = R.validate_parcels(st.session_state.parcels, min_area_m2=float(min_area), allow_multipolygon=allow_multi, max_vertices=int(max_vertices))
        if pack.empty:
            st.success("Every parcel passes the configured rule pack.")
        else:
            st.warning(f"{len(pack)} rule-pack violation(s) found.")
            st.dataframe(pack, use_container_width=True, hide_index=True)

    with tab3:
        from cadastre_core.services.geo import area_table

        areas = area_table(st.session_state.parcels)
        geod = R.geod_areas(st.session_state.parcels)
        merged = areas.merge(geod, on="parcel_id", how="inner")
        if not merged.empty:
            merged["delta_pct"] = ((merged["geod_area_m2"] - merged["area_m2"]) / merged["area_m2"] * 100.0).round(4)
            worst_delta = float(merged["delta_pct"].abs().max())
            st.markdown(f"Maximum UTM↔WGS84 divergence: **{worst_delta:.4f}%** — "
                        + ("negligible; UTM areas are survey-grade here." if worst_delta < 0.1 else "consider ellipsoidal areas near zone edges."))
            st.dataframe(merged[["parcel_id", "survey_no", "area_m2", "geod_area_m2", "area_ha", "geod_area_ha", "delta_pct"]], use_container_width=True, hide_index=True)

    st.markdown("#### 🗺️ Compliance map")
    st.caption("Amber — structures · Deep red — setback violations (rendered from the report).")
    m = map_view(height=520)
    if violations is not None and not violations.empty:
        GeoJson(
            violations.to_json(),
            name="Setback violations",
            style_function=lambda _: {"color": "#7f1d1d", "weight": 2.5, "fillColor": "#dc2626", "fillOpacity": 0.55},
        ).add_to(m)
    from streamlit_folium import st_folium

    st_folium(m, height=520, use_container_width=True, returned_objects=[])


    if not violations.empty and require_role("officer", "Compliance dispatch"):
        st.markdown("#### 📮 Dispatch worst violation")
        worst_row = violations.iloc[0]
        if st.button("🚀 Dispatch to officer queue", type="primary"):
            item = {
                "case_id": f"SET-{len(st.session_state.get('review_queue') or []) + 1:04d}",
                "survey_no": str(worst_row["survey_no"]),
                "issue": f"{worst_row['structure_id']} setback violation ({worst_row['violation_m']} m)",
                "area_m2": float(worst_row.get("violation_area_m2", 0.0)),
                "priority": "MEDIUM",
                "status": "Awaiting officer",
            }
            queue = st.session_state.get("review_queue") or []
            merged_queue = [item] + queue
            st.session_state["review_queue"] = merged_queue
            from cadastre_core.services import store

            store.replace_queue(merged_queue)
            log_action("Dispatch case", item["case_id"])
            announce("Compliance case dispatched")
            st.success(f"Dispatched {item['case_id']}.")
