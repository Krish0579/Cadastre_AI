"""Trilingual Localization Subsystem for CadastreAI Enterprise.

Supports English (en), தமிழ் (ta), and हिन्दी (hi).
Provides thread-safe, session-aware translation lookups for UI navigation,
cadastral terminology, legal deeds, and surveyor operations.
"""

from typing import Any, Dict
import streamlit as st

_STRINGS: Dict[str, Dict[str, str]] = {
    # Navigation Workspaces
    "nav_dashboard": {
        "en": "Command Center",
        "ta": "கட்டளை மையம்",
        "hi": "कमांड सेंटर",
    },
    "nav_copilot": {
        "en": "Bhu-Mitra AI Copilot",
        "ta": "பூ-மித்ரா AI வழிகாட்டி",
        "hi": "भू-मित्र AI सह-पायलट",
    },
    "nav_ingestion": {
        "en": "Data Ingestion",
        "ta": "தரவு உள்ளீடு",
        "hi": "डेटा इनपुट",
    },
    "nav_detection": {
        "en": "GeoAI Detection",
        "ta": "GeoAI எல்லை கண்டறிதல்",
        "hi": "GeoAI सीमा पहचान",
    },
    "nav_map_studio": {
        "en": "Map Studio & Parcels",
        "ta": "வரைபட ஸ்டுடியோ & நிலப்பகுதிகள்",
        "hi": "मानचित्र स्टूडियो व भूखंड",
    },
    "nav_cogo": {
        "en": "Survey & COGO",
        "ta": "நில அளவை & COGO கணிதம்",
        "hi": "भूमि सर्वेक्षण व COGO",
    },
    "nav_topology": {
        "en": "Topology & Compliance",
        "ta": "இடவியல் & சட்ட இணக்கம்",
        "hi": "टोपोलॉजी व वैधानिक अनुपालन",
    },
    "nav_terrain": {
        "en": "Terrain & DEM",
        "ta": "நிலப்பரப்பு & 3D மாதிரி",
        "hi": "धरातल व 3D मॉडल",
    },
    "nav_records": {
        "en": "Records & Deeds",
        "ta": "பட்டா / சிட்டா ஆவணங்கள்",
        "hi": "भू-अभिलेख व पट्टा विलेख",
    },

    # Section Headers
    "sec_survey_area": {
        "en": "📍 Survey Project & Area",
        "ta": "📍 நில அளவைத் திட்டம் & பகுதி",
        "hi": "📍 सर्वेक्षण परियोजना व क्षेत्र",
    },
    "sec_nav_group": {
        "en": "OPERATIONS · SPATIAL · LEGAL",
        "ta": "செயல்பாடுகள் · நிலப்பரப்பு · சட்டம்",
        "hi": "संचालन · स्थानिक · वैधानिक",
    },
    "sec_system_status": {
        "en": "SYSTEM STATUS",
        "ta": "கணினி நிலை",
        "hi": "प्रणाली स्थिति",
    },
    "sec_language": {
        "en": "🌐 Interface Language",
        "ta": "🌐 இடைமுக மொழி",
        "hi": "🌐 भाषा चयन",
    },

    # Common Cadastral Terms
    "survey_no": {
        "en": "Survey No.",
        "ta": "புல எண்",
        "hi": "खसरा / सर्वे सं.",
    },
    "village": {
        "en": "Village",
        "ta": "கிராமம்",
        "hi": "ग्राम",
    },
    "owner": {
        "en": "Owner / Title Holder",
        "ta": "நில உரிமையாளர் பெயர்",
        "hi": "भूस्वामी का नाम",
    },
    "area_cents": {
        "en": "Extent (Cents)",
        "ta": "பரப்பளவு (சென்ட்)",
        "hi": "क्षेत्रफल (सेंट)",
    },
    "area_sqm": {
        "en": "Area (m²)",
        "ta": "பரப்பளவு (ச.மீ)",
        "hi": "क्षेत्रफल (वर्ग मी.)",
    },
    "area_ha": {
        "en": "Area (Hectares)",
        "ta": "பரப்பளவு (ஹெக்டேர்)",
        "hi": "क्षेत्रफल (हेक्टेयर)",
    },
    "land_use": {
        "en": "Land Use",
        "ta": "நில வகைப்பாடு",
        "hi": "भूमि उपयोग",
    },
    "ulpin": {
        "en": "Bhu-Aadhaar (ULPIN)",
        "ta": "பூ-ஆதார் (ULPIN)",
        "hi": "भू-आधार (ULPIN)",
    },
    "fmb_ladder": {
        "en": "Statutory FMB Ladder Diagram",
        "ta": "FMB ஏணி வரைபடம் (G-கோடு)",
        "hi": "FMB लेडर आरेख (G-रेखा)",
    },
    "baseline_gline": {
        "en": "Primary Baseline (G-Line)",
        "ta": "முதன்மை அடிக்கோடு (G-கோடு)",
        "hi": "मुख्य आधार रेखा (G-लाइन)",
    },
    "offset_fline": {
        "en": "Offset Line (F-Line)",
        "ta": "செங்குத்துக் கோடு (F-கோடு)",
        "hi": "लंबवत रेखा (F-लाइन)",
    },
    "chainage": {
        "en": "Chainage along Baseline (m)",
        "ta": "அடிக்கோட்டு நீளம் (மீ)",
        "hi": "आधार रेखा पर दूरी (मी)",
    },
    "offset_distance": {
        "en": "Offset Distance (m)",
        "ta": "செங்குத்து இடைவெளி (மீ)",
        "hi": "लंब दूरी (मी)",
    },
    "side": {
        "en": "Side (Left/Right)",
        "ta": "பக்கம் (இடது/வலது)",
        "hi": "दिशा (बायां/दायां)",
    },
    "left": {
        "en": "Left",
        "ta": "இடது",
        "hi": "बायां",
    },
    "right": {
        "en": "Right",
        "ta": "வலது",
        "hi": "दायां",
    },

    # Operational Actions
    "btn_snap_90": {
        "en": "⚡ COGO 90° Snap",
        "ta": "⚡ 90° செங்குத்து சரிசெய்க",
        "hi": "⚡ 90° लंबवत संरेखण",
    },
    "btn_reset_vectors": {
        "en": "Reset Vectors",
        "ta": "எல்லைகளை மீட்டமை",
        "hi": "सीमाएं रीसेट करें",
    },
    "btn_issue_deed": {
        "en": "Seal & Issue Legal Patta",
        "ta": "முத்திரையிட்டு பட்டா வழங்குக",
        "hi": "पट्टा विलेख जारी करें",
    },
    "btn_export_notice": {
        "en": "Export Form VII Eviction Notice (PDF)",
        "ta": "படிவம் VII வெளியேற்ற அறிவிப்பு (PDF)",
        "hi": "प्रपत्र VII बेदखली नोटिस (PDF)",
    },
    "btn_commit_fabric": {
        "en": "Commit to Land Registry",
        "ta": "நிலப்பதிவேட்டில் உறுதிப்படுத்துக",
        "hi": "भू-अभिलेख में दर्ज करें",
    },
    "curtain_label": {
        "en": "Drag Curtain Divider (Raw Drone CV ⟵ ⟶ 90° COGO Survey Truth)",
        "ta": "திரையை நகர்த்துக (ட்ரோன் படம் ⟵ ⟶ 90° COGO துல்லிய எல்லை)",
        "hi": "पर्दा खिसकाएं (ड्रोन छवि ⟵ ⟶ 90° COGO शुद्ध सीमा)",
    },
}


def get_current_locale() -> str:
    """Returns the currently active locale ('en', 'ta', 'hi')."""
    return st.session_state.get("locale", "en")


def t(key: str, default: str = "") -> str:
    """Translates a key into the currently active locale."""
    loc = get_current_locale()
    entry = _STRINGS.get(key)
    if entry:
        return entry.get(loc) or entry.get("en") or default or key
    return default or key
