"""Parcel Operations — split, merge, edit and retire parcels with audit."""

import geopandas as gpd
import pandas as pd
import streamlit as st

from ui.components import (
    bump_version,
    hero,
    log_action,
    parcel_ids,
    pick,
    require_parcels,
    safe_index,
)


def _recompute_area_ha(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    from cadastre_core.services.geo import to_utm

    if gdf.empty:
        return gdf
    utm = to_utm(gdf)
    gdf = gdf.copy()
    gdf["area_ha"] = [round(float(g.area) / 10000.0, 4) for g in utm.geometry]
    return gdf


def render() -> None:
    from shapely.geometry import LineString
    from shapely.ops import split as shp_split, unary_union

    hero(
        "Parcel fabric mutations",
        "Parcel Operations",
        "Split, merge, edit or retire parcels. Every mutation is geometry-validated, measured in UTM "
        "and recorded in the operations audit trail.",
        ["Split", "Merge", "Edit attributes", "Audited"],
    )
    st.write("")

    if not require_parcels():
        return

    ids = parcel_ids()
    chosen = pick(ids, st.session_state.get("selected"))
    if chosen is None:
        st.warning("No parcels available.")
        return
    idx = safe_index(ids, chosen)
    chosen = st.selectbox("Working parcel", ids, index=idx)
    st.session_state.selected = chosen
    parcels: gpd.GeoDataFrame = st.session_state.parcels
    row = parcels[parcels["parcel_id"].astype(str) == chosen].iloc[0]

    info1, info2, info3 = st.columns(3)
    from cadastre_core.services.geo import to_utm

    utm_geom = to_utm(gpd.GeoDataFrame([row], geometry="geometry", crs=parcels.crs)).geometry.iloc[0]
    info1.metric("Measured area", f"{utm_geom.area / 10000.0:.4f} ha")
    info2.metric("Perimeter", f"{utm_geom.length:.1f} m")
    info3.metric("Land use", str(row.get("land_use", "—")))

    tab_split, tab_merge, tab_edit, tab_del = st.tabs(["🧩 Split", "🔗 Merge", "✏️ Edit", "🗑️ Retire"])

    with tab_split:
        pct = st.slider("Cut position (% of extent)", 10, 90, 50, key="split_pct")
        direction = st.radio("Cut direction", ["Vertical", "Horizontal"], horizontal=True, key="split_dir")
        if st.button("Execute split", type="primary"):
            minx, miny, maxx, maxy = row.geometry.bounds
            if direction == "Vertical":
                xx = minx + (maxx - minx) * pct / 100.0
                cutter = LineString([(xx, miny - 1e-4), (xx, maxy + 1e-4)])
            else:
                yy = miny + (maxy - miny) * pct / 100.0
                cutter = LineString([(minx - 1e-4, yy), (maxx + 1e-4, yy)])
            parts = [g for g in getattr(shp_split(row.geometry, cutter), "geoms", []) if g.geom_type in ("Polygon", "MultiPolygon")]
            if len(parts) < 2:
                st.error("Cut line did not intersect the parcel — adjust position/direction.")
            else:
                children = []
                for suffix, part in zip(["A", "B", "C", "D"][: len(parts)], parts):
                    child = row.to_dict()
                    child["geometry"] = part
                    child["parcel_id"] = f"{chosen}-{suffix}"
                    child["survey_no"] = f"{row['survey_no']}/{suffix}"
                    children.append(child)
                remaining = parcels[parcels["parcel_id"].astype(str) != chosen]
                rebuilt = _recompute_area_ha(gpd.GeoDataFrame(children, geometry="geometry", crs=parcels.crs))
                st.session_state.parcels = _recompute_area_ha(gpd.GeoDataFrame(remaining, geometry="geometry", crs=parcels.crs))
                st.session_state.parcels = pd.concat([st.session_state.parcels, rebuilt], ignore_index=True)
                st.session_state.selected = f"{chosen}-A"
                bump_version()
                log_action("Split", f"{chosen} → {len(parts)} parts at {pct}% ({direction.lower()})")
                st.success(f"Split {chosen} into {len(parts)} children: {', '.join(c['parcel_id'] for c in children)}.")

    with tab_merge:
        others = [i for i in ids if i != chosen]
        picks = st.multiselect("Parcels to absorb into the working parcel", others)
        if st.button("Execute merge", type="primary", disabled=not picks):
            keep = parcels[parcels["parcel_id"].astype(str) == chosen]
            absorb = parcels[parcels["parcel_id"].astype(str).isin(picks)]
            merged_geom = unary_union(list(keep.geometry) + list(absorb.geometry))
            merged = keep.iloc[0].to_dict()
            merged["geometry"] = merged_geom
            rest = parcels[~parcels["parcel_id"].astype(str).isin([chosen] + picks)]
            out = gpd.GeoDataFrame([merged], geometry="geometry", crs=parcels.crs)
            st.session_state.parcels = _recompute_area_ha(pd.concat([rest, out], ignore_index=True))
            bump_version()
            log_action("Merge", f"{chosen} + {len(picks)} neighbours")
            st.success(f"Merged {len(picks) + 1} parcels into {chosen}.")

    with tab_edit:
        with st.form("edit_parcel"):
            owner = st.text_input("Owner", value=str(row.get("owner", "")))
            village = st.text_input("Village", value=str(row.get("village", "")))
            land_use = st.selectbox(
                "Land use",
                ["Residential", "Agricultural", "Commercial", "Industrial", "Government", "Water body"],
                index=safe_index(["Residential", "Agricultural", "Commercial", "Industrial", "Government", "Water body"], str(row.get("land_use", ""))),
            )
            if st.form_submit_button("Save attributes", type="primary"):
                mask = parcels["parcel_id"].astype(str) == chosen
                st.session_state.parcels.loc[mask, "owner"] = owner
                st.session_state.parcels.loc[mask, "village"] = village
                st.session_state.parcels.loc[mask, "land_use"] = land_use
                bump_version()
                log_action("Edit parcel", f"{chosen} · owner={owner} · use={land_use}")
                st.success("Attributes saved.")

    with tab_del:
        confirm = st.checkbox("I understand this removes the parcel from the fabric", key="del_confirm")
        if st.button("Retire parcel", disabled=not confirm, type="primary"):
            st.session_state.parcels = parcels[parcels["parcel_id"].astype(str) != chosen].reset_index(drop=True)
            st.session_state.selected = pick(parcel_ids(), None)
            bump_version()
            log_action("Retire parcel", chosen)
            st.success(f"Parcel {chosen} retired.")
