"""Analytics — processing statistics and land-administration charts."""

import streamlit as st

from ui.components import hero, kpi_row, require_parcels


def render() -> None:
    import altair as alt
    import pandas as pd

    from cadastre_core.services.ai import change_detection, per_parcel_confidence
    from cadastre_core.services.geo import area_table, topology

    hero(
        "Land administration analytics",
        "Analytics & Statistics",
        "Processing KPIs and land-administration intelligence computed live from the working fabric — "
        "no hardcoded figures.",
        ["Live metrics", "Land use mix", "Coverage", "Change intel"],
    )
    st.write("")

    if not require_parcels():
        return

    parcels = st.session_state.parcels
    areas = area_table(parcels)
    topo = topology(parcels)
    conf = per_parcel_confidence(parcels)
    changes = change_detection(parcels)

    total_km = float(areas["perimeter_m"].sum()) / 1000.0
    vertices = int(areas["vertices"].sum())
    kpi_row(
        [
            {"label": "Boundary traced", "value": f"{total_km:.2f} km", "mini": "sum of parcel perimeters", "tone": "primary", "icon": "📏"},
            {"label": "Vertices", "value": vertices, "mini": "fabric nodes", "tone": "info", "icon": "•"},
            {"label": "Structures", "value": len(st.session_state.structures), "mini": "footprints", "tone": "good", "icon": "🏠"},
            {"label": "Mean confidence", "value": f"{float(conf.mean()) * 100:.1f}%", "mini": "boundary extraction", "tone": "good", "icon": "🎯"},
            {"label": "Topology score", "value": f"{topo['score']:.1f}%", "mini": f"{topo['overlaps']} overlaps · {topo['gaps']} gaps", "tone": "warn" if topo["score"] < 95 else "good", "icon": "🧩"},
            {"label": "Change events", "value": int((changes["event"] != "Stable").sum()), "mini": "vs previous cycle", "tone": "warn", "icon": "🔁"},
        ]
    )
    st.write("")

    use_mix = areas.groupby("land_use").agg(area_ha=("area_ha", "sum"), parcels=("parcel_id", "count")).reset_index()
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("#### 🥧 Land use mix (share of area)")
        pie = (
            alt.Chart(use_mix)
            .mark_arc(innerRadius=55, outerRadius=110)
            .encode(theta="area_ha:Q", color=alt.Color("land_use:N", legend=alt.Legend(title=None)), tooltip=["land_use", "area_ha", "parcels"])
            .properties(height=290)
        )
        st.altair_chart(pie, use_container_width=True)
    with c2:
        st.markdown("#### 📊 Parcels per land use")
        bar = (
            alt.Chart(use_mix)
            .mark_bar(cornerRadius=6)
            .encode(
                x=alt.X("land_use:N", sort="-y", title=""),
                y=alt.Y("parcels:Q", title="Parcels"),
                color=alt.Color("land_use:N", legend=None),
            )
            .properties(height=290)
        )
        st.altair_chart(bar, use_container_width=True)

    c3, c4 = st.columns(2)
    with c3:
        st.markdown("#### 🎯 Area vs boundary confidence")
        scatter = (
            alt.Chart(areas)
            .mark_circle(size=90, opacity=0.75, color="#4f46e5")
            .encode(
                x=alt.X("area_ha:Q", title="Measured area (ha)"),
                y=alt.Y("confidence:Q" if "confidence" in areas.columns else "area_ha:Q", title="Boundary confidence" if "confidence" in areas.columns else "Area"),
                tooltip=["parcel_id", "survey_no", "owner", "area_ha"],
            )
            .properties(height=290)
        )
        if "confidence" not in areas.columns:
            merged = areas.copy()
            merged["confidence"] = [float(conf.iloc[i]) for i in range(len(merged))]
            scatter = (
                alt.Chart(merged)
                .mark_circle(size=90, opacity=0.75, color="#4f46e5")
                .encode(x="area_ha:Q", y=alt.Y("confidence:Q", scale=alt.Scale(domain=[0.82, 1.0])), tooltip=["parcel_id", "survey_no", "owner", "area_ha", "confidence"])
                .properties(height=290)
            )
        st.altair_chart(scatter, use_container_width=True)
    with c4:
        st.markdown("#### 🔁 Change events by class")
        ev = changes.groupby("event").agg(n=("parcel_id", "count"), mean_delta=("delta_pct", "mean")).reset_index()
        chart = (
            alt.Chart(ev)
            .mark_bar(cornerRadius=6)
            .encode(
                x=alt.X("event:N", sort=["Shrink", "Stable", "Growth"], title=""),
                y=alt.Y("n:Q", title="Parcels"),
                color=alt.Color("event:N", scale=alt.Scale(domain=["Shrink", "Stable", "Growth"], range=["#dc2626", "#94a3b8", "#16a34a"]), legend=None),
            )
            .properties(height=290)
        )
        st.altair_chart(chart, use_container_width=True)

    st.markdown("#### 🏘️ Village coverage")
    coverage = (
        parcels.assign(pid=parcels["parcel_id"].astype(str))
        .groupby("village", dropna=False)
        .agg(parcels=("pid", "count"))
        .reset_index()
    )
    coverage["village"] = coverage["village"].fillna("—")
    st.dataframe(coverage, use_container_width=True, hide_index=True)
