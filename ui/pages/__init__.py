"""Page registry — 8 focused workspaces for the CadastreAI Enterprise platform."""

from typing import Callable, Dict, NamedTuple

from ui.pages import (
    cogo,
    copilot,
    dashboard,
    detection,
    ingestion,
    map_studio,
    records,
    terrain,
    topology,
)


class Page(NamedTuple):
    icon: str
    render: Callable[[], None]
    role: str


PAGES: Dict[str, Page] = {
    "Command Center":        Page("🛰️", dashboard.render,   "viewer"),
    "Bhu-Mitra AI Copilot":  Page("🧠", copilot.render,     "viewer"),
    "Data Ingestion":        Page("📂", ingestion.render,   "surveyor"),
    "GeoAI Detection":       Page("🤖", detection.render,   "viewer"),
    "Map Studio & Parcels":  Page("🗺️", map_studio.render,  "surveyor"),
    "Survey & COGO":         Page("📐", cogo.render,        "viewer"),
    "Topology & Compliance": Page("🧪", topology.render,    "viewer"),
    "Terrain & DEM":         Page("⛰️", terrain.render,     "viewer"),
    "Records & Deeds":       Page("📜", records.render,     "officer"),
}

__all__ = ["PAGES", "Page"]
