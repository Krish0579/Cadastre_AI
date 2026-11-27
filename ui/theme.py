import streamlit as st

LUMINOUS = {
    "surface-0": "#f8fafc",
    "surface-1": "#ffffff",
    "surface-2": "#f1f5f9",
    "surface-3": "#e2e8f0",
    "text-primary": "#0f172a",
    "text-secondary": "#475569",
    "text-muted": "#64748b",
    "border-subtle": "#e2e8f0",
    "border-strong": "#cbd5e1",
    "accent": "#2563eb",
    "accent-hover": "#1d4ed8",
    "accent-muted": "#eff6ff",
    "success": "#059669",
    "success-muted": "#ecfdf5",
    "warning": "#d97706",
    "warning-muted": "#fffbeb",
    "danger": "#dc2626",
    "danger-muted": "#fef2f2",
    "info": "#0284c7",
    "info-muted": "#f0f9ff",
    "shadow-sm": "0 1px 2px 0 rgba(0, 0, 0, 0.05)",
    "shadow-md": "0 4px 12px -1px rgba(15, 23, 42, 0.08), 0 2px 4px -1px rgba(15, 23, 42, 0.04)",
    "shadow-lg": "0 12px 24px -3px rgba(15, 23, 42, 0.12), 0 4px 6px -2px rgba(15, 23, 42, 0.05)"
}


def inject(theme_name: str = "Luminous") -> None:
    palette = LUMINOUS
    
    css_vars = "\n".join([f"    --{k}: {v};" for k, v in palette.items()])
    
    css = f"""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap');

    :root {{
{css_vars}
    }}

    /* Global Typography & Canvas */
    html, body, .stApp {{
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
        background-color: var(--surface-0);
        color: var(--text-primary);
    }}
    
    code, pre, .font-mono {{
        font-family: 'JetBrains Mono', monospace;
    }}

    /* Container Spacing */
    .block-container {{
        max-width: 1520px;
        padding: 1rem 2rem 3rem 2rem;
    }}

    /* Hide default elements */
    #MainMenu, footer {{
        display: none !important;
    }}

    /* Header styling */
    header[data-testid="stHeader"] {{
        background: var(--surface-0);
        background-color: rgba(var(--surface-0), 0.8);
        backdrop-filter: blur(8px);
        border-bottom: 1px solid var(--border-subtle);
    }}

    /* Typography Hierarchy */
    h1, h2, h3, h4, h5, h6 {{
        color: var(--text-primary);
        font-weight: 700;
        letter-spacing: -0.01em;
        margin-bottom: 0.5rem;
    }}
    h1 {{ font-size: 2rem; }}
    h2 {{ font-size: 1.5rem; }}
    h3 {{ font-size: 1.25rem; font-weight: 600; }}
    h4 {{ font-size: 1.1rem; font-weight: 600; }}

    /* Sidebar styling */
    [data-testid="stSidebar"] {{
        background-color: var(--surface-1);
        border-right: 1px solid var(--border-subtle);
    }}
    
    /* Page Header */
    .page-header {{
        background-color: var(--surface-1);
        border: 1px solid var(--border-subtle);
        border-left: 3px solid var(--accent);
        border-radius: 8px;
        padding: 1.5rem 2rem;
        margin-bottom: 2rem;
        box-shadow: var(--shadow-sm);
        display: flex;
        justify-content: space-between;
        align-items: center;
    }}
    
    .page-header h2 {{
        margin: 0;
        font-size: 1.5rem;
        font-weight: 700;
    }}
    
    .page-header .subtitle {{
        margin: 0.25rem 0 0 0;
        color: var(--text-secondary);
        font-size: 0.95rem;
    }}

    /* KPI / Metric Cards */
    .stat-grid {{
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
        gap: 1rem;
        margin-bottom: 1.5rem;
    }}

    .kpi {{
        background-color: var(--surface-1);
        border: 1px solid var(--border-subtle);
        border-top: 3px solid var(--accent);
        border-radius: 8px;
        padding: 1.25rem;
        box-shadow: var(--shadow-sm);
        transition: transform 0.2s ease, box-shadow 0.2s ease;
        position: relative;
    }}
    
    .kpi:hover {{
        transform: translateY(-2px);
        box-shadow: var(--shadow-md);
    }}
    
    .kpi .lab {{
        color: var(--text-secondary);
        font-size: 0.875rem;
        font-weight: 500;
        text-transform: uppercase;
        letter-spacing: 0.05em;
        margin-bottom: 0.5rem;
    }}
    
    .kpi .val {{
        color: var(--text-primary);
        font-size: 1.75rem;
        font-weight: 700;
        line-height: 1.2;
    }}
    
    .kpi .mini {{
        color: var(--text-muted);
        font-size: 0.8rem;
        margin-top: 0.25rem;
    }}
    
    .kpi .ico {{
        position: absolute;
        top: 1.25rem;
        right: 1.25rem;
        color: var(--text-muted);
        font-size: 1.25rem;
        opacity: 0.5;
    }}

    /* General Panel/Card */
    .panel {{
        background-color: var(--surface-1);
        border: 1px solid var(--border-subtle);
        border-radius: 8px;
        padding: 1.5rem;
        box-shadow: var(--shadow-sm);
        margin-bottom: 1.5rem;
    }}
    
    .section-hdr {{
        font-size: 1.1rem;
        font-weight: 600;
        color: var(--text-primary);
        border-bottom: 1px solid var(--border-subtle);
        padding-bottom: 0.75rem;
        margin-bottom: 1.25rem;
    }}

    /* Badges */
    .badge {{
        display: inline-flex;
        align-items: center;
        padding: 0.25rem 0.6rem;
        border-radius: 9999px;
        font-size: 0.75rem;
        font-weight: 600;
        line-height: 1;
    }}
    
    .badge.good {{
        background-color: var(--success-muted);
        color: var(--success);
        border: 1px solid var(--success);
    }}
    
    .badge.warn {{
        background-color: var(--warning-muted);
        color: var(--warning);
        border: 1px solid var(--warning);
    }}
    
    .badge.danger {{
        background-color: var(--danger-muted);
        color: var(--danger);
        border: 1px solid var(--danger);
    }}
    
    .badge.info {{
        background-color: var(--info-muted);
        color: var(--info);
        border: 1px solid var(--info);
    }}

    /* Buttons */
    .stButton > button {{
        background-color: var(--surface-2);
        color: var(--text-primary);
        border: 1px solid var(--border-subtle);
        border-radius: 8px;
        padding: 0.5rem 1rem;
        font-weight: 500;
        transition: all 0.2s ease;
    }}
    
    .stButton > button:hover {{
        background-color: var(--surface-3);
        border-color: var(--border-strong);
        transform: translateY(-1px);
    }}
    
    .stButton > button:active {{
        transform: scale(0.98);
    }}
    
    .stButton > button[kind="primary"] {{
        background-color: var(--accent);
        color: white;
        border: none;
    }}
    
    .stButton > button[kind="primary"]:hover {{
        background-color: var(--accent-hover);
    }}

    /* Forms & Inputs */
    input, textarea, [data-baseweb="select"] {{
        background-color: var(--surface-0) !important;
        border: 1px solid var(--border-strong) !important;
        border-radius: 6px !important;
        color: var(--text-primary) !important;
    }}
    
    input:focus, textarea:focus, [data-baseweb="select"]:focus-within {{
        border-color: var(--accent) !important;
        box-shadow: 0 0 0 1px var(--accent) !important;
    }}

    /* DataFrames */
    div[data-testid="stDataFrame"] {{
        border: 1px solid var(--border-subtle);
        border-radius: 8px;
        overflow: hidden;
    }}

    /* Tabs */
    .stTabs [data-baseweb="tab-list"] {{
        border-bottom: 1px solid var(--border-subtle);
        background-color: transparent;
        gap: 2rem;
    }}
    
    .stTabs [data-baseweb="tab"] {{
        background-color: transparent;
        border: none;
        color: var(--text-secondary);
        font-weight: 500;
        padding-top: 1rem;
        padding-bottom: 1rem;
    }}
    
    .stTabs [aria-selected="true"] {{
        color: var(--accent) !important;
        border-bottom: 2px solid var(--accent) !important;
    }}

    /* Pipeline Nodes */
    .pipeline-flow-container {{
        display: flex;
        align-items: center;
        gap: 0.5rem;
        padding: 1.5rem;
        background: var(--surface-1);
        border-radius: 8px;
        border: 1px solid var(--border-subtle);
        overflow-x: auto;
    }}
    
    .p-step {{
        display: flex;
        flex-direction: column;
        align-items: center;
        gap: 0.5rem;
        min-width: 100px;
    }}
    
    .p-step-icon {{
        width: 32px;
        height: 32px;
        border-radius: 50%;
        background-color: var(--surface-3);
        color: var(--text-secondary);
        display: flex;
        align-items: center;
        justify-content: center;
        font-weight: 600;
        border: 2px solid var(--border-subtle);
    }}
    
    .p-step.done .p-step-icon {{
        background-color: var(--success-muted);
        color: var(--success);
        border-color: var(--success);
    }}
    
    .p-step.active .p-step-icon {{
        background-color: var(--accent-muted);
        color: var(--accent);
        border-color: var(--accent);
        box-shadow: 0 0 0 3px var(--accent-muted);
    }}
    
    .p-step-title {{
        font-size: 0.75rem;
        font-weight: 600;
        color: var(--text-primary);
        text-align: center;
    }}
    
    .p-step-time {{
        font-size: 0.7rem;
        color: var(--text-muted);
    }}
    
    .p-connector {{
        height: 2px;
        flex: 1;
        background-color: var(--border-strong);
        min-width: 40px;
    }}
    
    .p-connector.done {{
        background-color: var(--success);
    }}

    /* Telemetry HUD */
    .telemetry-hud {{
        background: #0f172a; /* Always dark for HUD */
        border: 1px solid rgba(255, 255, 255, 0.1);
        border-radius: 8px;
        padding: 0.75rem 1.5rem;
        display: flex;
        align-items: center;
        gap: 2rem;
        backdrop-filter: blur(12px);
        box-shadow: var(--shadow-md);
        margin-bottom: 1.5rem;
    }}
    
    .telemetry-item {{
        display: flex;
        flex-direction: column;
        gap: 0.25rem;
    }}
    
    .telemetry-label {{
        color: #94a3b8;
        font-size: 0.7rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.05em;
    }}
    
    .telemetry-val {{
        color: #f8fafc;
        font-family: 'JetBrains Mono', monospace;
        font-size: 1.1rem;
        font-weight: 500;
    }}
    
    .telemetry-pulse-dot {{
        width: 8px;
        height: 8px;
        background-color: #10b981;
        border-radius: 50%;
        animation: radar-pulse 2s infinite;
    }}

    /* Maps & Overlays */
    iframe {{
        border-radius: 8px;
        border: 1px solid var(--border-subtle);
        box-shadow: var(--shadow-sm);
    }}
    
    .chip-strip {{
        position: absolute;
        bottom: 20px;
        left: 20px;
        display: flex;
        gap: 0.5rem;
        z-index: 1000;
    }}
    
    .mchip {{
        background: var(--surface-1);
        border: 1px solid var(--border-subtle);
        padding: 0.5rem 1rem;
        border-radius: 6px;
        font-size: 0.85rem;
        font-weight: 500;
        box-shadow: var(--shadow-sm);
    }}

    /* Curtain Comparison */
    .curtain-wrapper {{
        position: relative;
        border-radius: 8px;
        overflow: hidden;
        border: 1px solid var(--border-subtle);
    }}

    /* Camera Presets */
    .preset-row {{
        display: flex;
        gap: 0.5rem;
        flex-wrap: wrap;
        margin-bottom: 1rem;
    }}
    
    .preset-chip {{
        padding: 0.4rem 0.75rem;
        border-radius: 6px;
        font-size: 0.8rem;
        font-weight: 500;
        cursor: pointer;
        background: var(--surface-2);
        border: 1px solid var(--border-subtle);
        color: var(--text-secondary);
        transition: all 0.2s;
    }}
    
    .preset-chip:hover {{
        background: var(--surface-3);
    }}
    
    .preset-chip.active {{
        background: var(--accent-muted);
        border-color: var(--accent);
        color: var(--accent);
    }}

    /* Empty State */
    .empty-state {{
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        padding: 4rem 2rem;
        text-align: center;
        background: var(--surface-1);
        border: 1px dashed var(--border-strong);
        border-radius: 8px;
        color: var(--text-muted);
    }}

    /* Radar Beacon Animation */
    @keyframes radar-pulse {{
        0% {{ box-shadow: 0 0 0 0 rgba(16, 185, 129, 0.7); }}
        70% {{ box-shadow: 0 0 0 10px rgba(16, 185, 129, 0); }}
        100% {{ box-shadow: 0 0 0 0 rgba(16, 185, 129, 0); }}
    }}
    
    .radar-beacon {{
        position: relative;
        display: inline-flex;
        align-items: center;
        justify-content: center;
    }}
    
    .radar-dot {{
        width: 10px;
        height: 10px;
        background-color: var(--success);
        border-radius: 50%;
        animation: radar-pulse 2s infinite;
    }}

    /* File Uploader */
    [data-testid="stFileUploadDropzone"] {{
        border: 2px dashed var(--border-strong) !important;
        border-radius: 8px !important;
        background-color: var(--surface-0) !important;
    }}
    
    [data-testid="stFileUploadDropzone"]:hover {{
        border-color: var(--accent) !important;
        background-color: var(--surface-2) !important;
    }}

    /* Custom Scrollbar */
    ::-webkit-scrollbar {{
        width: 6px;
        height: 6px;
    }}
    ::-webkit-scrollbar-track {{
        background: var(--surface-0);
    }}
    ::-webkit-scrollbar-thumb {{
        background: var(--border-strong);
        border-radius: 3px;
    }}
    ::-webkit-scrollbar-thumb:hover {{
        background: var(--text-muted);
    }}

    /* Responsive */
    @media (max-width: 1200px) {{
        .block-container {{
            padding: 1rem 1.5rem 2rem 1.5rem;
        }}
    }}
    
    @media (max-width: 768px) {{
        .block-container {{
            padding: 1rem 1rem 1.5rem 1rem;
        }}
        .stat-grid {{
            grid-template-columns: 1fr;
        }}
        .telemetry-hud {{
            flex-direction: column;
            align-items: flex-start;
            gap: 1rem;
        }}
    }}

    
    /* Clean Modern UI Theme */
    .stApp {{
        background: linear-gradient(135deg, #f8fafc 0%, #edf2f7 50%, #f1f5f9 100%) !important;
    }}
    
    header[data-testid="stHeader"] {{
        background: transparent !important;
    }}
    
    section[data-testid="stSidebar"] {{
        background-color: #ffffff !important;
        border-right: 1px solid #e2e8f0 !important;
        box-shadow: 2px 0 8px rgba(0, 0, 0, 0.03);
    }}
</style>
"""
    st.markdown(css, unsafe_allow_html=True)