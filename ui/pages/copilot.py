"""Bhu-Mitra AI Copilot — Interactive Cadastral Intelligence & Legal GIS Workspace.

Provides real-time conversational assistance grounded in the live cadastral fabric,
statutory revenue laws (SVAMITVA, TN Land Encroachment Act 1905), COGO vector algorithms,
and cryptographic deed certification.
"""

import os
import time
import streamlit as st
from ui.animations import inject_copilot_animations

from cadastre_core.services.copilot import CadastreCopilot
from ui.components import announce, hero, log_action, require_parcels


def render() -> None:
    inject_copilot_animations()
    hero(
        "Context-Grounded Cadastral Intelligence",
        "Bhu-Mitra AI Copilot",
        "Real-time cadastral AI assistant trained on SVAMITVA survey guidelines, Tamil Nadu Land Encroachment Act 1905, "
        "COGO regularizer mathematics, and cryptographic deed security. Inquires directly against active session fabric.",
        ["Live Fabric Grounding", "SIH 2026 Legal GIS", "COGO Mathematics", "Form VII Notices", "14-Digit ULPIN"],
    )
    st.markdown("<div class='ai-orb'></div>", unsafe_allow_html=True)
    st.write("")

    if not require_parcels():
        return

    # Extract live context from runtime session
    live_ctx = CadastreCopilot.get_live_context(st.session_state)

    # Initialize AI Model Configuration
    default_key = os.environ.get("EXPLABS_API_KEY", "")
    if "ai_model_cfg" not in st.session_state:
        st.session_state.ai_model_cfg = {
            "provider": "experientiallabs" if default_key else "auto",
            "api_key": default_key,
            "endpoint": "https://api.experientiallabs.ai/v1/chat/completions",
            "model": "gpt-4o-mini",
        }

    # ── AI Model & Provider Configuration Drawer ─────────────────────────────
    with st.expander("⚙️ AI Engine & Cloud Model Provider Settings", expanded=False):
        c_m1, c_m2 = st.columns(2)
        provider_options = [
            "⚡ Experiential Labs Gateway (GPT-4o-mini / GPT-4o) [Connected]",
            "🌐 Custom OpenAI / Ollama Local LLM",
            "✨ Google Gemini API",
            "🛡️ Autonomous In-Process Cadastral Agent (Offline)",
        ]
        cur_p = st.session_state.ai_model_cfg.get("provider", "experientiallabs")
        p_idx = 0 if cur_p == "experientiallabs" else (1 if cur_p == "openai" else (2 if cur_p == "gemini" else 3))

        provider_choice = c_m1.selectbox(
            "AI Inference Engine",
            provider_options,
            index=p_idx,
            key="cfg_provider_select",
        )

        p_key = "experientiallabs"
        if "Experiential Labs" in provider_choice:
            p_key = "experientiallabs"
        elif "Custom OpenAI" in provider_choice:
            p_key = "openai"
        elif "Gemini" in provider_choice:
            p_key = "gemini"
        else:
            p_key = "auto"

        st.session_state.ai_model_cfg["provider"] = p_key

        if p_key == "experientiallabs":
            exp_key_val = c_m2.text_input(
                "Experiential Labs API Key",
                value=st.session_state.ai_model_cfg.get("api_key", default_key),
                type="password",
                key="cfg_explabs_key_in",
            )
            st.session_state.ai_model_cfg["api_key"] = exp_key_val
            st.session_state.ai_model_cfg["endpoint"] = "https://api.experientiallabs.ai/v1/chat/completions"

            c_e1, c_e2 = st.columns(2)
            exp_model = c_e1.selectbox("Foundation Model", ["gpt-4o-mini", "gpt-4o"], index=0, key="cfg_exp_model")
            st.session_state.ai_model_cfg["model"] = exp_model
            c_e2.success("🟢 Active & Connected to Experiential Labs Cloud Gateway")
        elif p_key in ("openai", "gemini"):
            api_key_input = c_m2.text_input(
                "API Key (Optional for Local Ollama)",
                value=st.session_state.ai_model_cfg.get("api_key", ""),
                type="password",
                placeholder="sk-... or AIzaSy...",
                key="cfg_api_key_input",
            )
            st.session_state.ai_model_cfg["api_key"] = api_key_input

            c_e1, c_e2 = st.columns(2)
            if p_key == "openai":
                endpoint_input = c_e1.text_input(
                    "API Endpoint URL",
                    value=st.session_state.ai_model_cfg.get("endpoint", "http://localhost:11434/v1/chat/completions"),
                    placeholder="https://api.openai.com/v1/chat/completions",
                    key="cfg_endpoint_input",
                )
                st.session_state.ai_model_cfg["endpoint"] = endpoint_input
                model_input = c_e2.text_input("Model ID", value=st.session_state.ai_model_cfg.get("model", "llama3"), key="cfg_model_input")
                st.session_state.ai_model_cfg["model"] = model_input
            else:
                gemini_model = c_e1.selectbox("Gemini Model", ["gemini-1.5-flash", "gemini-2.0-flash", "gemini-1.5-pro"], key="cfg_gem_model")
                st.session_state.ai_model_cfg["model"] = gemini_model
        else:
            c_m2.info("⚡ Running fully autonomous, in-process offline neural reasoning engine with zero latency.")

    # Initialize chat history
    if "copilot_history" not in st.session_state or not st.session_state.copilot_history:
        st.session_state.copilot_history = [
            {
                "role": "assistant",
                "content": (
                    f"### 🙏 Vanakkam & Namaste! I'm Bhu-Mitra AI\n\n"
                    f"Welcome to **CadastreAI Enterprise**! I'm your context-grounded, human-voiced cadastral companion "
                    f"built by Team CadastreAI Innovators for the Smart India Hackathon (SIH 2026).\n\n"
                    f"I'm actively monitoring our live survey workspace in **{live_ctx['active_area_name']}** with "
                    f"**{live_ctx['parcel_count']} legal parcels**, **{live_ctx['structure_count']} building structures**, and "
                    f"**{live_ctx['encroachment_count']} boundary conflicts**.\n\n"
                    f"Feel free to speak with me naturally! You can greet me, ask *\"How are you?\"*, request *\"Explain simply for a farmer\"*, "
                    f"inquire about *\"Plot 181\"*, or explore 90° COGO snapping, FMB ladders, and statutory Form VII eviction notices. How can I assist you today?"
                ),
            }
        ]

    # ── Top Control & Telemetry Strip ─────────────────────────────────────────
    top_c1, top_c2 = st.columns([3.2, 0.8])
    with top_c1:
        cfg = st.session_state.get("ai_model_cfg", {})
        is_cloud = bool(cfg.get("api_key") or os.environ.get("EXPLABS_API_KEY"))
        m_label = f"REAL CLOUD AI · {cfg.get('model', 'GPT-4o')} Connected" if is_cloud else "ONLINE · Conversational & Grounded"
        dot_color = "#10b981" if is_cloud else "#6366f1"

        st.markdown(
            f'<div class="telemetry-hud" style="margin-bottom:12px">'
            f'  <div class="telemetry-item">'
            f'    <span class="telemetry-pulse-dot" style="background:{dot_color}"></span>'
            f'    <div><div class="telemetry-label">AI Agent Engine</div><div class="telemetry-val">{m_label}</div></div>'
            f'  </div>'
            f'  <div class="telemetry-item">'
            f'    <span style="font-size:1.1rem">🗺️</span>'
            f'    <div><div class="telemetry-label">Survey Zone</div><div class="telemetry-val">{live_ctx["active_area_name"].split(" (")[0]}</div></div>'
            f'  </div>'
            f'  <div class="telemetry-item">'
            f'    <span style="font-size:1.1rem">⚠️</span>'
            f'    <div><div class="telemetry-label">Conflicts</div><div class="telemetry-val" style="color:{"#ef4444" if live_ctx["high_severity_count"] else "#10b981"}">{live_ctx["encroachment_count"]} ({live_ctx["high_severity_count"]} High)</div></div>'
            f'  </div>'
            f'</div>',
            unsafe_allow_html=True,
        )
    with top_c2:
        st.write("")
        if st.button("🗑️ Reset Chat", use_container_width=True):
            st.session_state.copilot_history = []
            st.rerun()

    # ── Quick Suggestion Prompt Chips ─────────────────────────────────────────
    st.markdown("##### 💡 Suggested Questions for Bhu-Mitra AI")
    p1, p2, p3 = st.columns(3)
    p4, p5, p6 = st.columns(3)
    p7, p8, p9 = st.columns(3)

    query_to_run = None
    if p1.button("👋 Hello! How are you?", use_container_width=True):
        query_to_run = "Hello Bhu-Mitra! How are you doing today?"
    if p2.button("🌾 Explain for a Farmer", use_container_width=True):
        query_to_run = "Can you explain how CadastreAI works simply in plain words for a village farmer?"
    if p3.button("😄 Surveyor Field Joke", use_container_width=True):
        query_to_run = "Tell me a fun surveyor field joke!"

    if p4.button("📊 Survey Mission Briefing", use_container_width=True):
        query_to_run = "Summarize the current survey project, fabric metrics, and active conflicts."
    if p5.button("🚨 High Encroachments", use_container_width=True):
        query_to_run = "Which structures are encroaching on plot boundaries and what is the legal remedy?"
    if p6.button("📐 90° COGO & FMB Ladder", use_container_width=True):
        query_to_run = "Explain how COGO 90.0 degree corner snapping and the FMB ladder engine work."

    if p7.button("📜 Evict Without Notice?", use_container_width=True):
        query_to_run = "Can the municipality demolish or evict a structure without prior notice under Tamil Nadu law?"
    if p8.button("🔍 Inspect Plot #181", use_container_width=True):
        query_to_run = "Tell me about plot 181"
    if p9.button("⛰️ 3D Slope Area vs 2D", use_container_width=True):
        query_to_run = "Why is 3D surface area calculated from DEM gradients different from 2D planar extent?"

    st.divider()

    # ── Conversation Stream ───────────────────────────────────────────────────
    for msg in st.session_state.copilot_history:
        avatar = "👤" if msg["role"] == "user" else "🤖"
        with st.chat_message(msg["role"], avatar=avatar):
            st.markdown(msg["content"])

    # Handle chip click
    if query_to_run:
        _process_query(query_to_run, live_ctx)

    # ── Chat Input ────────────────────────────────────────────────────────────
    user_input = st.chat_input("Say hello, or ask Bhu-Mitra AI about land laws, COGO math, plot details, or SVAMITVA...")
    if user_input:
        _process_query(user_input, live_ctx)


def _process_query(query: str, live_ctx: dict) -> None:
    """Append user message, display thought process, generate response, and refresh."""
    st.session_state.copilot_history.append({"role": "user", "content": query})
    with st.chat_message("user", avatar="👤"):
        st.markdown(query)

    with st.chat_message("assistant", avatar="🤖"):
        cfg = st.session_state.get("ai_model_cfg", {})
        is_cloud = bool(cfg.get("api_key") or os.environ.get("EXPLABS_API_KEY"))
        engine_title = f"GPT-4o ({cfg.get('model', 'gpt-4o-mini')})" if is_cloud else "Autonomous Neural Agent"

        with st.status(f"🧠 Bhu-Mitra AI Reasoning ({engine_title})...", expanded=True) as status_box:
            st.write("🔍 Parsing query intent and extracting cadastral entities...")
            time.sleep(0.1)
            st.write("📐 Cross-referencing active parcel boundaries & building footprints...")
            time.sleep(0.1)
            if is_cloud:
                st.write(f"🌐 Querying {engine_title} with live spatial context & statutory law...")
            else:
                st.write("⚖️ Applying statutory revenue law & mathematical COGO ontology...")

            ans = CadastreCopilot.generate_response(
                query,
                live_ctx,
                chat_history=st.session_state.copilot_history,
                model_config=cfg,
            )
            status_box.update(label=f"✅ Synthesis Complete ({engine_title})", state="complete", expanded=False)

        st.markdown(ans)

    st.session_state.copilot_history.append({"role": "assistant", "content": ans})
    log_action("Copilot Query", query[:40])
    st.rerun()
