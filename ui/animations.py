import streamlit as st

def inject_dashboard_animations():
    css = """
    <style>
        /* React-Bits Style Magnetic Spotlight Cards */
        [data-testid="stMetric"] {
            background: rgba(255, 255, 255, 0.4) !important;
            backdrop-filter: blur(12px) !important;
            border: 1px solid rgba(255, 255, 255, 0.6) !important;
            padding: 1.5rem !important;
            border-radius: 20px !important;
            box-shadow: 0 4px 15px rgba(0, 0, 0, 0.02) !important;
            transition: all 0.4s cubic-bezier(0.16, 1, 0.3, 1) !important;
            position: relative;
            overflow: hidden;
            z-index: 1;
        }
        
        [data-testid="stMetric"]::before {
            content: '';
            position: absolute;
            top: 0; left: 0; right: 0; bottom: 0;
            background: radial-gradient(circle 600px at 50% 0%, rgba(59, 130, 246, 0.06), transparent 60%);
            z-index: -1;
            opacity: 0;
            transition: opacity 0.4s ease;
        }
        
        [data-testid="stMetric"]:hover {
            transform: translateY(-4px) !important;
            box-shadow: 0 15px 30px -8px rgba(59, 130, 246, 0.12), 0 0 0 1px rgba(59, 130, 246, 0.05) !important;
            background: rgba(255, 255, 255, 0.8) !important;
        }
        
        [data-testid="stMetric"]:hover::before {
            opacity: 1;
        }

        [data-testid="stMetricValue"] {
            font-size: 2.2rem !important;
            font-weight: 800 !important;
            letter-spacing: -0.04em !important;
            background: linear-gradient(135deg, #1e293b 0%, #3b82f6 100%);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
        }

        /* Glass Panels */
        .panel {
            background: rgba(255, 255, 255, 0.45) !important;
            backdrop-filter: blur(16px) saturate(160%);
            border: 1px solid rgba(255, 255, 255, 0.6);
            border-radius: 16px;
            transition: all 0.3s ease;
            box-shadow: 0 4px 6px rgba(0,0,0,0.01);
        }
        .panel:hover {
            background: rgba(255, 255, 255, 0.7) !important;
            transform: translateY(-2px);
            box-shadow: 0 8px 24px rgba(0,0,0,0.04);
            border-left: 4px solid #3b82f6;
        }

        /* Live Radar Pulse */
        @keyframes radarSweep {
            0% { box-shadow: 0 0 0 0 rgba(16, 185, 129, 0.5); }
            70% { box-shadow: 0 0 0 8px rgba(16, 185, 129, 0); }
            100% { box-shadow: 0 0 0 0 rgba(16, 185, 129, 0); }
        }
        .live-dot {
            display: inline-block;
            width: 8px; height: 8px;
            background-color: #10b981;
            border-radius: 50%;
            margin-right: 8px;
            animation: radarSweep 2s cubic-bezier(0.16, 1, 0.3, 1) infinite;
        }
    </style>
    """
    st.markdown(css, unsafe_allow_html=True)

def inject_copilot_animations():
    css = """
    <style>
        /* 3D Glassy AI Orb */
        @keyframes orbGlow {
            0% { box-shadow: inset 0 0 15px rgba(255,255,255,0.6), 0 0 15px rgba(99, 102, 241, 0.3); transform: rotate(0deg); }
            50% { box-shadow: inset 0 0 25px rgba(255,255,255,0.9), 0 0 35px rgba(236, 72, 153, 0.3); transform: rotate(180deg); }
            100% { box-shadow: inset 0 0 15px rgba(255,255,255,0.6), 0 0 15px rgba(99, 102, 241, 0.3); transform: rotate(360deg); }
        }
        .ai-orb {
            width: 60px; height: 60px;
            background: linear-gradient(135deg, rgba(99, 102, 241, 0.8), rgba(236, 72, 153, 0.8));
            border-radius: 50%;
            animation: orbGlow 6s infinite cubic-bezier(0.45, 0, 0.55, 1);
            margin: 0 auto;
            position: relative;
        }
        .ai-orb::after {
            content: '';
            position: absolute;
            top: 15%; left: 15%;
            width: 25%; height: 25%;
            background: radial-gradient(circle, rgba(255,255,255,0.9) 0%, transparent 70%);
            border-radius: 50%;
        }
        
        /* Fluid Chat Bubbles */
        div[data-testid="stChatMessage"] {
            border-radius: 16px;
            transition: all 0.25s cubic-bezier(0.16, 1, 0.3, 1);
            background-color: rgba(255, 255, 255, 0.3);
            border: 1px solid rgba(255,255,255,0.4);
            margin-bottom: 12px;
            padding: 1rem;
        }
        div[data-testid="stChatMessage"]:hover {
            background-color: rgba(255, 255, 255, 0.6);
            backdrop-filter: blur(8px);
            border-color: rgba(255,255,255,0.8);
            box-shadow: 0 4px 15px rgba(0,0,0,0.02);
            transform: translateX(2px);
        }
    </style>
    """
    st.markdown(css, unsafe_allow_html=True)

def inject_topology_animations():
    css = """
    <style>
        /* Linear-Style Data Tables */
        div[data-testid="stDataFrame"] {
            border-radius: 12px !important;
            overflow: hidden;
            box-shadow: 0 2px 8px rgba(0,0,0,0.02) !important;
            border: 1px solid rgba(226, 232, 240, 0.6) !important;
            background: rgba(255, 255, 255, 0.5);
            backdrop-filter: blur(10px);
        }
        div[data-testid="stDataFrame"] tr {
            transition: background-color 0.15s ease;
        }
        div[data-testid="stDataFrame"] tr:hover {
            background-color: rgba(248, 250, 252, 0.8) !important;
        }

        /* Shimmering Skeleton Alerts */
        @keyframes shimmerFast {
            0% { background-position: -200% 0; }
            100% { background-position: 200% 0; }
        }
        .shimmer-alert {
            background: linear-gradient(90deg, rgba(254, 242, 242, 0.4) 25%, rgba(254, 226, 226, 0.7) 50%, rgba(254, 242, 242, 0.4) 75%);
            background-size: 200% 100%;
            animation: shimmerFast 3s infinite linear;
            border-left: 4px solid #ef4444;
            padding: 14px;
            border-radius: 8px;
        }
    </style>
    """
    st.markdown(css, unsafe_allow_html=True)

def inject_ledger_animations():
    css = """
    <style>
        /* Cyberpunk Glitch Matrix Hash */
        @keyframes glitchMatrix {
            0% { background-position: 0% 50%; }
            50% { background-position: 100% 50%; }
            100% { background-position: 0% 50%; }
        }
        .crypto-hash {
            font-family: 'JetBrains Mono', monospace;
            background: linear-gradient(90deg, #059669, #0284c7, #7c3aed, #059669);
            background-size: 300% auto;
            color: transparent;
            -webkit-background-clip: text;
            background-clip: text;
            animation: glitchMatrix 5s linear infinite;
            font-weight: 700;
        }
        
        /* 3D Card Flip Certificate */
        .cert-container {
            background: rgba(255,255,255,0.6) !important;
            backdrop-filter: blur(12px) !important;
            border: 1px solid rgba(255,255,255,0.8) !important;
            border-top: 4px solid #10b981 !important;
            border-radius: 16px !important;
            transition: all 0.4s cubic-bezier(0.16, 1, 0.3, 1) !important;
        }
        .cert-container:hover {
            transform: translateY(-4px) !important;
            box-shadow: 0 12px 30px -10px rgba(0,0,0,0.06) !important;
        }
    </style>
    """
    st.markdown(css, unsafe_allow_html=True)
