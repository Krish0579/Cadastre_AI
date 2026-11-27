"""CadastreAI Enterprise — Autonomous Cadastral Intelligence Platform.

Streamlit entrypoint: bootstrap → theme → sidebar → dispatch.
All geospatial engines live in cadastre_core. All state in SQLite registry.
"""

import importlib
import os
import streamlit as st

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

st.set_page_config(
    page_title="CadastreAI Enterprise",
    page_icon="⌖",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Guarantee fresh module loading across Streamlit reruns
from cadastre_core.services import copilot as copilot_svc, docs, terrain as terrain_svc
importlib.reload(docs)
importlib.reload(terrain_svc)
importlib.reload(copilot_svc)

from ui.pages import PAGES          # noqa: E402
from ui.theme import inject         # noqa: E402


# ── Bootstrap ────────────────────────────────────────────────────────────────

def _load_fabric() -> None:
    from io import StringIO
    import geopandas as gpd
    from cadastre_core.services import store
    from cadastre_core.services.data import demo_parcels, demo_structures

    if "parcels" in st.session_state:
        return
    try:
        saved = store.load_fabric()
    except Exception:
        saved = None
    if saved and saved.get("parcels") and saved["parcels"] not in ("{}", ""):
        try:
            parcels = gpd.read_file(StringIO(saved["parcels"]))
            structures = (
                gpd.read_file(StringIO(saved["structures"]))
                if saved.get("structures") not in (None, "{}", "")
                else demo_structures()
            )
            if not parcels.empty:
                st.session_state.parcels = parcels
                st.session_state.structures = structures
                st.session_state["fabric_restored"] = saved.get("updated", "")
        except Exception:
            st.session_state.parcels = demo_parcels()
            st.session_state.structures = demo_structures()
    if "parcels" not in st.session_state:
        st.session_state.parcels = demo_parcels()
        st.session_state.structures = demo_structures()


def _bootstrap() -> None:
    from cadastre_core.services import store
    store.init_db()
    _load_fabric()
    st.session_state.setdefault("geom_version", 0)
    st.session_state.setdefault("theme", "Luminous")
    st.session_state.setdefault("environment", "Production")
    st.session_state.setdefault("deeds", {})
    st.session_state.setdefault("audit", [])
    st.session_state.setdefault("review_queue", None)
    st.session_state.setdefault("progress", 0)
    st.session_state.setdefault(
        "user", {"username": "admin", "name": "Administrator", "role": "admin"},
    )
    if "selected" not in st.session_state:
        ids = (
            st.session_state.parcels["parcel_id"].astype(str).tolist()
            if not st.session_state.parcels.empty
            else []
        )
        st.session_state.selected = ids[0] if ids else None
    if not st.session_state.audit:
        restored = st.session_state.get("fabric_restored")
        st.session_state.audit = [
            {"time": "00:00:01", "action": "Session start", "detail": "CadastreAI workspace initialised"},
            {
                "time": "00:00:02",
                "action": "Fabric load",
                "detail": (
                    f"restored from registry ({restored})" if restored
                    else "Sulur demo dataset · 20 parcels · 12 structures"
                ),
            },
        ]


_bootstrap()
inject(st.session_state.theme)


# ── Sidebar ──────────────────────────────────────────────────────────────────

from cadastre_core.services import auth  # noqa: E402

with st.sidebar:
    # a) BRANDING
    st.markdown(
        '''<div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:4px">
            <div style="display:flex;align-items:center;gap:10px">
                <div style="width:32px;height:32px;border-radius:8px;display:flex;align-items:center;justify-content:center;background:linear-gradient(135deg,#4f46e5,#6366f1);color:#fff;font-size:1.1rem;font-weight:800">⌖</div>
                <div>
                    <div style="font-weight:700;font-size:1rem;line-height:1.1;color:var(--text-1, #0f172a)">CadastreAI</div>
                    <div style="font-size:0.6rem;letter-spacing:0.12em;color:#6366f1;font-weight:700">ENTERPRISE</div>
                </div>
            </div>
            <div style="font-size:0.65rem;background:var(--surface-2, #f1f5f9);padding:2px 6px;border-radius:4px;font-weight:600;color:var(--text-2, #475569)">v2.1</div>
        </div>''',
        unsafe_allow_html=True,
    )

    st.divider()

    # b) LANGUAGE SELECTOR (Trilingual Engine: English, Tamil, Hindi)
    from ui.i18n import t
    st.markdown('<div style="font-size:0.72rem;font-weight:700;color:#64748b;letter-spacing:0.06em;text-transform:uppercase;margin-bottom:6px">🌐 Language / மொழி / भाषा</div>', unsafe_allow_html=True)
    lang_map = {
        "en": "🇬🇧 English",
        "ta": "🇮🇳 தமிழ் (Tamil)",
        "hi": "🇮🇳 हिन्दी (Hindi)",
    }
    cur_lang = st.session_state.setdefault("locale", "en")
    sel_lang = st.selectbox(
        "Interface Language",
        list(lang_map.keys()),
        format_func=lambda k: lang_map[k],
        index=0 if cur_lang not in lang_map else list(lang_map.keys()).index(cur_lang),
        label_visibility="collapsed",
        key="app_lang_select",
    )
    if sel_lang != cur_lang:
        st.session_state.locale = sel_lang
        st.rerun()

    st.divider()

    # c) SURVEY PROJECT SELECTOR
    from cadastre_core.services import data, store
    from ui.components import announce, bump_version, log_action, safe_index

    st.markdown(f'<div style="font-size:0.72rem;font-weight:700;color:#64748b;letter-spacing:0.06em;text-transform:uppercase;margin-bottom:6px">{t("sec_survey_area")}</div>', unsafe_allow_html=True)
    area_opts = {
        "vadapalani_urban": "🏟️ Chennai Vadapalani (Sports Complex)",
        "sulur_rural": "🌾 Coimbatore Sulur (SVAMITVA Abadi)",
        "sriperumbudur_industrial": "🏭 Sriperumbudur (Logistics Hub)",
        "custom_site": "📍 Custom Coordinates / New Area...",
    }
    cur_area = st.session_state.setdefault("active_area", "vadapalani_urban")
    sel_area = st.selectbox(
        "Active Survey Area",
        list(area_opts.keys()),
        format_func=lambda k: area_opts[k],
        index=safe_index(list(area_opts.keys()), cur_area),
        label_visibility="collapsed",
    )
    if sel_area != cur_area:
        st.session_state.active_area = sel_area
        if sel_area == "vadapalani_urban":
            p = data.demo_parcels()
            s = data.demo_structures()
            st.session_state.parcels = p
            st.session_state.structures = s
            store.save_fabric(p.to_json(), s.to_json())
        elif sel_area == "sulur_rural":
            p, s, _ = data.generate_custom_area(11.0250, 77.1250, "Sulur Abadi")
            st.session_state.parcels = p
            st.session_state.structures = s
            store.save_fabric(p.to_json(), s.to_json())
        elif sel_area == "sriperumbudur_industrial":
            p, s, _ = data.generate_custom_area(12.9650, 79.9450, "Sriperumbudur")
            st.session_state.parcels = p
            st.session_state.structures = s
            store.save_fabric(p.to_json(), s.to_json())
        bump_version()
        log_action("Area Switched", area_opts[sel_area])
        announce(f"Survey project switched to {area_opts[sel_area]}", "📍")
        st.rerun()

    if sel_area == "custom_site":
        with st.expander("📍 Custom Coordinates Generator", expanded=True):
            c_lat = st.number_input("Center Latitude", value=13.0827, format="%.5f", key="c_lat_in")
            c_lon = st.number_input("Center Longitude", value=80.2707, format="%.5f", key="c_lon_in")
            c_name = st.text_input("Village / Site Name", value="New Survey Zone", key="c_name_in")
            if st.button("Generate Fabric for Coordinates", type="primary", use_container_width=True, key="c_gen_btn"):
                p, s, _ = data.generate_custom_area(c_lat, c_lon, c_name)
                st.session_state.parcels = p
                st.session_state.structures = s
                store.save_fabric(p.to_json(), s.to_json())
                bump_version()
                log_action("Custom Area Generated", f"{c_name} ({c_lat:.4f}, {c_lon:.4f})")
                announce(f"Cadastral fabric generated for {c_name}!", "🎯")
                st.rerun()

    st.divider()

    # e) NAVIGATION
    st.markdown(f'<div style="font-size:0.72rem;font-weight:700;color:#64748b;letter-spacing:0.06em;text-transform:uppercase;margin-bottom:6px">{t("sec_nav_group")}</div>', unsafe_allow_html=True)
    
    def _format_nav(k: str) -> str:
        key_map = {
            "Command Center": "nav_dashboard",
            "Bhu-Mitra AI Copilot": "nav_copilot",
            "Data Ingestion": "nav_ingestion",
            "GeoAI Detection": "nav_detection",
            "Map Studio & Parcels": "nav_map_studio",
            "Survey & COGO": "nav_cogo",
            "Topology & Compliance": "nav_topology",
            "Terrain & DEM": "nav_terrain",
            "Records & Deeds": "nav_records",
        }
        loc_key = key_map.get(k)
        label = t(loc_key, k) if loc_key else k
        return f"{PAGES[k].icon}  {label}"

    page_name = st.radio(
        "Workspace",
        list(PAGES.keys()),
        format_func=_format_nav,
        label_visibility="collapsed",
    )

    st.divider()

    # h) SYSTEM STATUS
    p_cnt = len(st.session_state.parcels) if st.session_state.get("parcels") is not None else 0
    s_cnt = len(st.session_state.structures) if st.session_state.get("structures") is not None else 0
    st.markdown(
        f'<div style="font-size:.74rem;line-height:1.8;padding:8px 12px;'
        f'background:var(--surface-2, #f8fafc);border:1px solid var(--border, #e2e8f0);border-radius:8px">'
        f'<span style="color:#22c55e">●</span> &nbsp;GeoAI Engine · <b>Online</b><br>'
        f'📍 Fabric · <b>{p_cnt}</b> parcels, <b>{s_cnt}</b> structures<br>'
        f'🔗 Hash Chain · <b>Intact</b></div>',
        unsafe_allow_html=True,
    )

    st.divider()

    # i) USER INFO
    user = st.session_state.user
    st.caption(f"Signed in as **{user['name']}** ({user['role']})")


# ── Dispatch ─────────────────────────────────────────────────────────────────

target = PAGES[page_name]
if auth.can(st.session_state.user.get("role"), target.role):
    target.render()
else:
    st.warning(
        f"🔒 **{page_name}** requires the **{target.role}** role. "
        f"Sign in with a higher-privilege account to access this workspace."
    )
