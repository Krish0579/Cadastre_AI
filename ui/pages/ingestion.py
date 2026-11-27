"""Data Ingestion Hub — Multi-Format Vector & Raster Ingestion Pipeline."""

import io
import json
import tempfile
from typing import Any, Dict, Optional, Tuple

import geopandas as gpd
import pandas as pd
import rasterio
import streamlit as st

from cadastre_core.services.data import demo_parcels, demo_structures, generate_custom_area
from cadastre_core.services.docs import encroachment_csv, parcels_csv
from cadastre_core.services.geo import dissolve_slivers, regularize, topology
from cadastre_core.services.store import clear_fabric, save_fabric
from cadastre_core.services.terrain import colormap_png, raster_metadata, raster_preview
from ui.components import (
    announce,
    badge,
    bump_version,
    get_encroachment_cache,
    hero,
    log_action,
    require_role,
    status_pill,
)


def _load_vector_raw(name: str, data: bytes) -> Tuple[Optional[gpd.GeoDataFrame], Dict[str, Any]]:
    meta = {
        "filename": name,
        "size_kb": round(len(data) / 1024.0, 1),
        "format": name.rsplit(".", 1)[-1].upper(),
        "crs": "Unknown",
        "features": 0,
        "valid_geom": 0,
        "invalid_geom": 0,
        "errors": [],
    }
    lower = name.lower()
    gdf = None

    try:
        if lower.endswith((".geojson", ".json")):
            gdf = gpd.read_file(io.BytesIO(data))
        elif lower.endswith(".gpkg"):
            with tempfile.NamedTemporaryFile(suffix=".gpkg", delete=False) as tmp:
                tmp.write(data)
                path = tmp.name
            gdf = gpd.read_file(path)
        elif lower.endswith(".csv"):
            df = pd.read_csv(io.BytesIO(data))
            cols = {c.lower().strip(): c for c in df.columns}
            if "wkt" in cols:
                from shapely import wkt as shp_wkt
                df["geometry"] = df[cols["wkt"]].apply(shp_wkt.loads)
                gdf = gpd.GeoDataFrame(df, geometry="geometry", crs="EPSG:4326")
            elif "lon" in cols and "lat" in cols:
                gdf = gpd.GeoDataFrame(
                    df,
                    geometry=gpd.points_from_xy(df[cols["lon"]], df[cols["lat"]]),
                    crs="EPSG:4326",
                )
            else:
                meta["errors"].append("CSV must contain 'lon'/'lat' or 'wkt' column.")
                return None, meta
        else:
            meta["errors"].append("Unsupported vector format. Use GeoJSON, GPKG, or CSV.")
            return None, meta

        if gdf is not None and not gdf.empty:
            meta["crs"] = str(gdf.crs) if gdf.crs else "None (Assuming EPSG:4326)"
            meta["features"] = len(gdf)
            val_mask = gdf.geometry.is_valid
            meta["valid_geom"] = int(val_mask.sum())
            meta["invalid_geom"] = int((~val_mask).sum())
    except Exception as exc:
        meta["errors"].append(str(exc))
        return None, meta

    return gdf, meta


def render() -> None:
    hero(
        "Standardized GIS Data Onboarding",
        "Data Ingestion Hub",
        "Multi-stage vector validation pipeline, drone orthomosaic ingestion, CRS normalization, "
        "and cadastral fabric backup/exports.",
        ["GeoJSON", "GeoPackage", "CSV WKT", "GeoTIFF Orthomosaic", "Auto-Reprojection"],
    )

    if not require_role("surveyor", "Data ingestion"):
        return

    tab_vec, tab_raster, tab_bench, tab_export = st.tabs([
        "📥 Vector Import Pipeline",
        "🛰️ Drone Orthomosaic (GeoTIFF)",
        "📍 Benchmark Survey Projects",
        "💾 Maintenance & Exports",
    ])

    # ── Tab 1: Guided Vector Import Pipeline ─────────────────────────────
    with tab_vec:
        st.markdown("#### 1️⃣ Step 1: Upload Vector Layer")
        vf = st.file_uploader(
            "Upload cadastral vectors (GeoJSON, GeoPackage, CSV)",
            type=["geojson", "json", "gpkg", "csv"],
            key="vec_uploader_step",
        )

        if vf is not None:
            loaded_gdf, meta = _load_vector_raw(vf.name, vf.getvalue())

            st.write("")
            st.markdown("#### 2️⃣ Step 2: Layer Inspection & Validation Summary")
            
            c_info1, c_info2, c_info3, c_info4 = st.columns(4)
            c_info1.metric("File Size", f"{meta['size_kb']} KB", f"{meta['format']} Format")
            c_info2.metric("Features Detected", f"{meta['features']}", "parcels / polygons")
            c_info3.metric("Detected CRS", meta['crs'].split("/")[-1])
            readiness = "READY" if not meta["errors"] and meta["features"] > 0 else "REVIEW"
            c_info4.markdown(f"**Import Readiness:**<br>{badge(readiness, 'good' if readiness == 'READY' else 'danger')}", unsafe_allow_html=True)

            if meta["errors"]:
                for err in meta["errors"]:
                    st.error(f"Validation issue: {err}")

            if loaded_gdf is not None and not loaded_gdf.empty:
                st.write("")
                st.markdown("#### 3️⃣ Step 3: Layer Attribute Preview & Reprojection")
                disp_df = loaded_gdf.drop(columns="geometry", errors="ignore").head(8)
                st.dataframe(disp_df, use_container_width=True, hide_index=True)

                if loaded_gdf.crs is None or loaded_gdf.crs.to_string() != "EPSG:4326":
                    st.info(f"ℹ️ Layer CRS is `{meta['crs']}`. It will be automatically projected to EPSG:4326 for GIS compliance.")

                st.write("")
                st.markdown("#### 4️⃣ Step 4: Import Confirmation")
                import_mode = st.radio("Import Target Mode", ["Replace active cadastral fabric", "Append to existing fabric"], horizontal=True)

                if st.button("✓ Confirm & Ingest Layer into Cadastre Fabric", type="primary", use_container_width=True):
                    try:
                        # Reproject to 4326
                        if loaded_gdf.crs is None:
                            loaded_gdf = loaded_gdf.set_crs("EPSG:4326")
                        elif loaded_gdf.crs.to_string() != "EPSG:4326":
                            loaded_gdf = loaded_gdf.to_crs("EPSG:4326")

                        if import_mode == "Replace active cadastral fabric":
                            st.session_state.parcels = loaded_gdf
                        else:
                            cur_p = getattr(st.session_state, "parcels", gpd.GeoDataFrame())
                            st.session_state.parcels = pd.concat([cur_p, loaded_gdf], ignore_index=True)

                        bump_version()
                        log_action("Vector Ingestion", f"{vf.name} · {len(loaded_gdf)} features imported")
                        announce(f"Ingested {len(loaded_gdf)} parcels from {vf.name}", "📥")
                        st.success(f"Successfully onboarded {len(loaded_gdf)} cadastral parcels into active workspace!")
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Ingestion commit failed: {exc}")

    # ── Tab 2: Drone Raster Orthomosaic Ingestion ────────────────────────
    with tab_raster:
        st.markdown("#### 🛰️ Drone Orthomosaic Ingestion (GeoTIFF)")
        st.caption("Upload high-resolution orthomosaics generated from drone photogrammetry to serve as base map overlays.")

        rf = st.file_uploader("Upload Drone Orthomosaic (.tif, .tiff)", type=["tif", "tiff"], key="raster_uploader_key")
        if rf is not None and st.button("Inspect Metadata & Bind Map Overlay", type="primary", use_container_width=True):
            try:
                with tempfile.NamedTemporaryFile(suffix=".tif", delete=False) as tmp:
                    tmp.write(rf.getvalue())
                    path = tmp.name

                meta = raster_metadata(path)
                meta["name"] = rf.name
                st.session_state["raster_meta"] = meta

                if meta["crs"].upper() in ("EPSG:4326", "EPSG:4326 "):
                    preview = raster_preview(path)
                    preview["name"] = rf.name
                    st.session_state["raster_overlay"] = preview
                    log_action("Raster ingest", f"{rf.name} · overlay enabled")
                    st.success("Orthomosaic active map overlay bound successfully!")
                    announce("Drone orthomosaic bound to map!", "🗺️")
                else:
                    log_action("Raster ingest", f"{rf.name} · preview only")
                    st.info(f"Raster CRS is `{meta['crs']}`. Bound as inspector preview.")

                r_c1, r_c2, r_c3, r_c4 = st.columns(4)
                r_c1.metric("Resolution", f"{meta.get('res_x', 0):.4f}°")
                r_c2.metric("Raster Bands", f"{meta.get('bands', 1)}")
                r_c3.metric("Raster Width", f"{meta.get('width', 0)} px")
                r_c4.metric("Raster Height", f"{meta.get('height', 0)} px")

                with rasterio.open(path) as src:
                    data = src.read(1, out_shape=(min(src.height, 380), min(src.width, 380)))
                st.image(colormap_png(data.astype("float64")), caption=f"Orthomosaic Preview: {rf.name}", use_container_width=True)
            except Exception as exc:
                st.error(f"Raster inspection failed: {exc}")

        if st.session_state.get("raster_overlay"):
            if st.button("🚫 Remove Active Drone Map Overlay", use_container_width=True):
                st.session_state.pop("raster_overlay", None)
                st.rerun()

    # ── Tab 3: Benchmark Survey Projects & Site Synthesizer ───────────────
    with tab_bench:
        st.markdown("#### 📍 Pre-Configured Benchmark Survey Projects")
        st.caption("Quickly load pre-aligned ground truth datasets for hackathon evaluation and demonstrations.")

        b1, b2, b3 = st.columns(3)
        with b1:
            st.markdown(
                '<div class="panel" style="padding:14px;height:100%">'
                '<b>🏟️ Chennai Vadapalani</b>'
                '<div style="font-size:0.75rem;color:var(--text-muted);margin:4px 0 10px">Urban Sports Complex & Layout (20 Parcels · 12 Buildings)</div>'
                '</div>',
                unsafe_allow_html=True,
            )
            if st.button("Load Vadapalani Urban", key="btn_load_vada", use_container_width=True):
                p = demo_parcels()
                s = demo_structures()
                st.session_state.parcels = p
                st.session_state.structures = s
                st.session_state["active_area"] = "vadapalani_urban"
                save_fabric(p.to_json(), s.to_json())
                bump_version()
                log_action("Load Area", "Vadapalani Sports & Urban Complex")
                announce("Loaded Vadapalani Urban Complex", "🏟️")
                st.rerun()

        with b2:
            st.markdown(
                '<div class="panel" style="padding:14px;height:100%">'
                '<b>🌾 Coimbatore Sulur</b>'
                '<div style="font-size:0.75rem;color:var(--text-muted);margin:4px 0 10px">SVAMITVA Rural Abadi Layout (Agricultural & Settlement)</div>'
                '</div>',
                unsafe_allow_html=True,
            )
            if st.button("Load Sulur SVAMITVA", key="btn_load_sulur", use_container_width=True):
                p, s, _ = generate_custom_area(11.0250, 77.1250, "Sulur Abadi")
                st.session_state.parcels = p
                st.session_state.structures = s
                st.session_state["active_area"] = "sulur_rural"
                save_fabric(p.to_json(), s.to_json())
                bump_version()
                log_action("Load Area", "Sulur SVAMITVA Rural Abadi")
                announce("Loaded Sulur Rural Abadi", "🌾")
                st.rerun()

        with b3:
            st.markdown(
                '<div class="panel" style="padding:14px;height:100%">'
                '<b>🏭 Sriperumbudur Corridor</b>'
                '<div style="font-size:0.75rem;color:var(--text-muted);margin:4px 0 10px">Industrial Warehousing Hub & Logistics Corridors</div>'
                '</div>',
                unsafe_allow_html=True,
            )
            if st.button("Load Sriperumbudur Corridor", key="btn_load_sri", use_container_width=True):
                p, s, _ = generate_custom_area(12.9650, 79.9450, "Sriperumbudur")
                st.session_state.parcels = p
                st.session_state.structures = s
                st.session_state["active_area"] = "sriperumbudur_industrial"
                save_fabric(p.to_json(), s.to_json())
                bump_version()
                log_action("Load Area", "Sriperumbudur Logistics Corridor")
                announce("Loaded Sriperumbudur Industrial Hub", "🏭")
                st.rerun()

        st.write("")
        with st.expander("📍 Generate Cadastral Fabric for Custom GPS Coordinates"):
            c_lat = st.number_input("Center Latitude", value=13.0827, format="%.5f", key="syn_lat")
            c_lon = st.number_input("Center Longitude", value=80.2707, format="%.5f", key="syn_lon")
            c_name = st.text_input("Village / Layout Name", value="New Survey Zone", key="syn_name")
            if st.button("Generate Fabric for Coordinates", type="primary", use_container_width=True):
                p, s, _ = generate_custom_area(c_lat, c_lon, c_name)
                st.session_state.parcels = p
                st.session_state.structures = s
                save_fabric(p.to_json(), s.to_json())
                bump_version()
                log_action("Custom Area", f"{c_name} ({c_lat:.4f}, {c_lon:.4f})")
                announce(f"Generated fabric for {c_name}", "🎯")
                st.rerun()

    # ── Tab 4: Maintenance & Data Exports ────────────────────────────────
    with tab_export:
        st.markdown("#### 🛠️ Fabric Health & Regularization")
        if st.button("🛠️ Execute Batch Geometry Auto-Repair (Slivers & Invalids)", type="primary", use_container_width=True):
            if st.session_state.get("parcels") is not None:
                st.session_state.parcels = dissolve_slivers(regularize(st.session_state.parcels))
                if st.session_state.get("structures") is not None and not st.session_state.structures.empty:
                    st.session_state.structures = regularize(st.session_state.structures)
                bump_version()
                log_action("Fabric Maintenance", "Batch geometry repair executed")
                announce("Cadastral fabric regularized and repaired", "🛠️")
                st.success("Geometry auto-repair pass complete!")
                st.rerun()

        st.write("")
        st.markdown("#### 💾 Cadastral Fabric Exports")
        if st.session_state.get("parcels") is not None and not st.session_state.parcels.empty:
            parcels = st.session_state.parcels
            exp_c1, exp_c2, exp_c3 = st.columns(3)
            with exp_c1:
                st.download_button(
                    "⬇️ Export GeoJSON Layer",
                    data=parcels.to_json(),
                    file_name="cadastreai_parcels.geojson",
                    mime="application/geo+json",
                    use_container_width=True,
                )
            with exp_c2:
                st.download_button(
                    "⬇️ Export Parcel Register (CSV)",
                    data=parcels_csv(parcels),
                    file_name="cadastreai_parcel_register.csv",
                    mime="text/csv",
                    use_container_width=True,
                )
            with exp_c3:
                enc = get_encroachment_cache()
                st.download_button(
                    "⬇️ Export Encroachment Report (CSV)",
                    data=encroachment_csv(enc if enc is not None else gpd.GeoDataFrame()),
                    file_name="cadastreai_encroachments.csv",
                    mime="text/csv",
                    use_container_width=True,
                )
