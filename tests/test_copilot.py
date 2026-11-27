"""Automated Unit Tests for CadastreCopilot Intelligence Engine."""

import os
import tempfile
os.environ["CADASTREAI_DB"] = os.path.join(tempfile.mkdtemp(prefix="cadastre_copilot_"), "registry.db")

import pytest
from shapely.geometry import Polygon
import geopandas as gpd

from cadastre_core.services.copilot import CadastreCopilot
from cadastre_core.services.data import demo_parcels, demo_structures


class MockSessionState:
    def __init__(self):
        self.parcels = demo_parcels()
        self.structures = demo_structures()
        self.active_area = "vadapalani_urban"
        self.selected = "TN-CHN-VAD-181"
        self.deeds = {"TN-CHN-VAD-181": {"digest": "abc12345"}}
        self.encroachment_cache = None


def test_copilot_get_live_context():
    state = MockSessionState()
    ctx = CadastreCopilot.get_live_context(state)
    assert ctx["parcel_count"] == 20
    assert ctx["structure_count"] == 12
    assert "Chennai Vadapalani" in ctx["active_area_name"]
    assert ctx["selected_parcel"] is not None
    assert ctx["selected_parcel"]["parcel_id"] == "TN-CHN-VAD-181"
    assert ctx["selected_parcel"]["cents"] > 0


def test_copilot_project_summary_query():
    state = MockSessionState()
    ctx = CadastreCopilot.get_live_context(state)
    ans = CadastreCopilot.generate_response("Summarize current project status", ctx)
    assert "Mission Intelligence Briefing" in ans
    assert "georeferenced parcels" in ans
    assert "TN-CHN-VAD-181" in ans


def test_copilot_cogo_query():
    state = MockSessionState()
    ctx = CadastreCopilot.get_live_context(state)
    ans = CadastreCopilot.generate_response("How does 90 degree COGO corner snapping work?", ctx)
    assert "Coordinate Geometry (COGO)" in ans
    assert "Douglas-Peucker" in ans
    assert "90.0" in ans
    assert "Bowditch" in ans


def test_copilot_encroachment_query():
    state = MockSessionState()
    ctx = CadastreCopilot.get_live_context(state)
    ans = CadastreCopilot.generate_response("What is the Form VII eviction notice under Tamil Nadu law?", ctx)
    assert "Statutory Encroachment Intelligence" in ans
    assert "Form VII" in ans
    assert "Act III of 1905" in ans


def test_copilot_3d_terrain_query():
    state = MockSessionState()
    ctx = CadastreCopilot.get_live_context(state)
    ans = CadastreCopilot.generate_response("Why is 3D surface area different from 2D planar area?", ctx)
    assert "3D Topographical Surface Metric Engine" in ans
    assert "A_{3D}" in ans
    assert "DEM" in ans


def test_copilot_deeds_query():
    state = MockSessionState()
    ctx = CadastreCopilot.get_live_context(state)
    ans = CadastreCopilot.generate_response("Explain the 14-digit Bhu-Aadhaar ULPIN and DigiLocker", ctx)
    assert "Bhu-Aadhaar (ULPIN)" in ans
    assert "RSA-PSS" in ans
    assert "SHA-256" in ans


def test_copilot_specific_plot_query():
    state = MockSessionState()
    ctx = CadastreCopilot.get_live_context(state)
    ans = CadastreCopilot.generate_response("Tell me about plot 181", ctx)
    assert "Parcel Deep-Dive: PLOT 181" in ans
    assert "Recorded Owner" in ans


def test_copilot_greetings():
    state = MockSessionState()
    ctx = CadastreCopilot.get_live_context(state)
    
    # English
    ans_en = CadastreCopilot.generate_response("Hello", ctx)
    assert "Bhu-Mitra AI" in ans_en
    assert "Chennai Vadapalani" in ans_en
    
    # Tamil
    ans_ta = CadastreCopilot.generate_response("Vanakkam", ctx)
    assert "Vanakkam" in ans_ta
    assert "Bhu-Mitra AI" in ans_ta
    
    # Hindi
    ans_hi = CadastreCopilot.generate_response("Namaste", ctx)
    assert "Namaste" in ans_hi
    assert "Bhu-Mitra AI" in ans_hi


def test_copilot_wellbeing():
    state = MockSessionState()
    ctx = CadastreCopilot.get_live_context(state)
    ans = CadastreCopilot.generate_response("How are you doing today?", ctx)
    assert "doing wonderfully" in ans.lower() or "how are you" in ans.lower()
    assert "cadastral" in ans.lower()


def test_copilot_identity():
    state = MockSessionState()
    ctx = CadastreCopilot.get_live_context(state)
    ans = CadastreCopilot.generate_response("Who are you and what is your purpose?", ctx)
    assert "Bhu-Mitra AI" in ans
    assert "Smart India Hackathon" in ans or "SIH 2026" in ans
    assert "SVAMITVA" in ans


def test_copilot_humanity():
    state = MockSessionState()
    ctx = CadastreCopilot.get_live_context(state)
    ans = CadastreCopilot.generate_response("Are you a real human or an AI?", ctx)
    assert "Land Rights" in ans
    assert "surveyor" in ans.lower()


def test_copilot_gratitude_and_farewell():
    state = MockSessionState()
    ctx = CadastreCopilot.get_live_context(state)
    
    ans_thanks = CadastreCopilot.generate_response("Thank you so much for your help!", ctx)
    assert "welcome" in ans_thanks.lower()
    
    ans_bye = CadastreCopilot.generate_response("Goodbye, see you tomorrow!", ctx)
    assert "goodbye" in ans_bye.lower() or "take care" in ans_bye.lower()


def test_copilot_humor():
    state = MockSessionState()
    ctx = CadastreCopilot.get_live_context(state)
    ans = CadastreCopilot.generate_response("Tell me a surveyor joke", ctx)
    assert "parcels" in ans.lower() or "surveyor" in ans.lower() or "misclosure" in ans.lower() or "rtk" in ans.lower()


def test_copilot_farmer_plain():
    state = MockSessionState()
    ctx = CadastreCopilot.get_live_context(state)
    ans = CadastreCopilot.generate_response("Explain simply for a farmer in plain words", ctx)
    assert "Explained Simply" in ans or "Citizen & Farmer" in ans
    assert "Drone" in ans
    assert "Bhu-Aadhaar" in ans


def test_copilot_fmb_ladder():
    state = MockSessionState()
    ctx = CadastreCopilot.get_live_context(state)
    ans = CadastreCopilot.generate_response("How does the FMB ladder baseline and offset work?", ctx)
    assert "Field Measurement Book (FMB) Ladder" in ans
    assert "G-Line" in ans
    assert "F-Lines" in ans
    assert "Offset" in ans


def test_copilot_multi_turn_history():
    state = MockSessionState()
    ctx = CadastreCopilot.get_live_context(state)
    
    # Simulate turn 1: user asks about plot 182
    history = [
        {"role": "user", "content": "Tell me about plot 182"},
        {"role": "assistant", "content": "### 📍 Parcel Deep-Dive: PLOT 182\nHere is plot 182..."}
    ]
    # Turn 2: user asks "who owns it?" without retyping "plot 182"
    ans = CadastreCopilot.generate_response("Who is the owner of this plot?", ctx, chat_history=history)
    assert "PLOT 182" in ans
    assert "Recorded Owner" in ans
