"""
Generates the complete CSS stylesheet for Mem AssUI from centralized tokens.

All reusable class definitions are here — no scattered inline styles.
"""

from ui.theme import tokens as T
from ui.theme.effects import all_effects_css


def _base_reset() -> str:
    return f"""
/* ── Base Reset & App Canvas ───────────────────────────────────────────── */

.stApp {{
    background: {T.BACKGROUND} !important;
    color: {T.TEXT_PRIMARY};
    font-family: {T.BODY};
}}

/* Remove Streamlit default padding/margins that conflict with wide mode
   (`.main` is legacy; 1.52 exposes it as stMainBlockContainer) */
.main .block-container,
[data-testid="stMainBlockContainer"] {{
    padding-top: 0 !important;
    padding-bottom: 6rem !important;
}}

/* Hide Streamlit footer and toolbar */
footer {{ display: none !important; }}
#MainMenu {{ visibility: hidden !important; }}
/* Collapse the header chrome to zero height so the canvas starts at the top.
   Do NOT use display:none on it — the sidebar reopen button lives inside the
   header toolbar and must stay reachable when the sidebar is closed. */
header[data-testid="stHeader"] {{
    background: transparent !important;
    height: 0 !important;
    min-height: 0 !important;
    padding: 0 !important;
    overflow: visible !important;
}}
/* Hide every element in the header toolbar except the sidebar-reopen button. */
header[data-testid="stHeader"] [data-testid="stToolbar"] > div {{
    display: none !important;
}}
header[data-testid="stHeader"] [data-testid="stToolbar"] > div:has([data-testid="stExpandSidebarButton"]) {{
    display: contents !important;
}}
header[data-testid="stHeader"] [data-testid="stToolbar"] > div:has([data-testid="stExpandSidebarButton"]) > :not(:has([data-testid="stExpandSidebarButton"])) {{
    display: none !important;
}}
/* Sidebar reopen button — pinned top-left whenever the sidebar is collapsed. */
[data-testid="stExpandSidebarButton"] {{
    position: fixed !important;
    top: 12px !important;
    left: 12px !important;
    z-index: 999999 !important;
    display: inline-flex !important;
    align-items: center !important;
    justify-content: center !important;
    background: rgba(4, 12, 4, 0.85) !important;
    border: 1px solid {T.BORDER} !important;
    border-radius: {T.RADIUS_SM} !important;
    color: {T.TEXT_SECONDARY} !important;
    cursor: pointer !important;
    padding: 2px !important;
    transition: border-color {T.TRANSITION_FAST}, color {T.TRANSITION_FAST}, box-shadow {T.TRANSITION_FAST} !important;
}}
[data-testid="stExpandSidebarButton"]:hover {{
    color: {T.GREEN} !important;
    border-color: {T.BORDER_STRONG} !important;
    box-shadow: {T.GLOW_SM} !important;
}}
[data-testid="stExpandSidebarButton"] svg {{
    color: inherit !important;
    fill: inherit !important;
}}
"""


def _typography() -> str:
    return f"""
/* ── Typography ────────────────────────────────────────────────────────── */

h1, h2, h3, h4, h5, h6 {{
    font-family: {T.DISPLAY};
    color: {T.TEXT_PRIMARY};
    letter-spacing: {T.SPACING_DISPLAY};
}}

p, li, span {{
    color: {T.TEXT_SECONDARY};
}}

code, pre {{
    font-family: {T.MONO};
    color: {T.GREEN};
    background: {T.SURFACE};
    border: 1px solid {T.BORDER};
    border-radius: {T.RADIUS_SM};
}}
"""


def _sidebar() -> str:
    return f"""
/* ── Sidebar ───────────────────────────────────────────────────────────── */

section[data-testid="stSidebar"] {{
    background: linear-gradient(180deg, #040c04 0%, #051005 100%) !important;
    border-right: 1px solid {T.BORDER_STRONG} !important;
    box-shadow: 4px 0 24px rgba(0, 255, 102, 0.06);
}}

section[data-testid="stSidebar"] > div {{
    background: transparent;
    padding: 0;
}}

section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {{
    padding-top: 0 !important;
    margin-top: 0 !important;
}}

/* Hide Streamlit's own sidebar logo — the mem-brand block replaces it */
section[data-testid="stSidebar"] [data-testid="stSidebarLogo"],
section[data-testid="stSidebar"] [data-testid="stLogoSpacer"] {{
    display: none !important;
}}

/* Sidebar collapse button ("<<") — floats top-right while the sidebar is
   open. Keeping the header readable (not height:0) is what makes the toggle
   clickable. */
section[data-testid="stSidebar"] [data-testid="stSidebarHeader"] {{
    position: absolute !important;
    top: 16px !important;
    right: 0.5px !important;
    left: auto !important;
    width: auto !important;
    height: auto !important;
    min-height: 0 !important;
    padding: 0 !important;
    background: transparent !important;
    border: none !important;
    z-index: 999999 !important;
    display: flex !important;
    align-items: center !important;
    justify-content: flex-end !important;
}}

section[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] {{
    display: inline-flex !important;
    align-items: center !important;
    justify-content: center !important;
    color: {T.TEXT_SECONDARY} !important;
    cursor: pointer !important;
    border-radius: {T.RADIUS_SM} !important;
    transition: color {T.TRANSITION_FAST}, text-shadow {T.TRANSITION_FAST} !important;
}}
section[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"]:hover {{
    color: {T.GREEN} !important;
    text-shadow: {T.GLOW_SM} !important;
}}
section[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] svg {{
    color: inherit !important;
    fill: inherit !important;
}}

/* Sidebar Streamlit widget overrides */
section[data-testid="stSidebar"] .stTextInput {{
    margin-bottom: 10px;
}}

section[data-testid="stSidebar"] .stExpander {{
    background: transparent !important;
    border: 1px solid {T.BORDER} !important;
    border-radius: {T.RADIUS_MD} !important;
}}

section[data-testid="stSidebar"] .stExpander summary {{
    color: {T.TEXT_SECONDARY} !important;
    font-family: {T.MONO};
    font-size: {T.SIZE_LABEL};
    letter-spacing: {T.SPACING_LABEL};
}}

section[data-testid="stSidebar"] .stSuccess,
section[data-testid="stSidebar"] .stWarning,
section[data-testid="stSidebar"] .stInfo {{
    margin-top: 8px;
    margin-bottom: 0;
    font-size: {T.SIZE_CAPTION};
}}
"""


def _brand() -> str:
    return f"""
/* ── Brand ─────────────────────────────────────────────────────────────── */

.mem-brand {{
    padding: 24px 20px 8px 20px;
}}

.mem-brand-title {{
    font-family: {T.DISPLAY};
    font-size: {T.SIZE_HEADING};
    font-weight: {T.WEIGHT_BOLD};
    color: {T.GREEN_BRIGHT};
    letter-spacing: {T.SPACING_DISPLAY};
    text-transform: uppercase;
    margin: 0 0 2px 0;
    text-shadow: 0 0 12px rgba(57, 255, 136, 0.4);
    line-height: 1.1;
}}

.mem-brand-subtitle {{
    font-family: {T.MONO};
    font-size: {T.SIZE_CAPTION};
    color: {T.TEXT_SECONDARY};
    letter-spacing: {T.SPACING_LABEL};
    text-transform: uppercase;
    margin: 0 0 4px 0;
}}

.mem-brand-tag {{
    font-family: {T.MONO};
    font-size: {T.SIZE_CAPTION};
    color: {T.GREEN_SOFT};
    letter-spacing: {T.SPACING_MONO};
    margin: 0;
}}
"""


def _section() -> str:
    return f"""
/* ── Section Headers ───────────────────────────────────────────────────── */

.mem-section-header {{
    font-family: {T.MONO};
    font-size: {T.SIZE_CAPTION};
    font-weight: {T.WEIGHT_BOLD};
    color: {T.GREEN};
    letter-spacing: {T.SPACING_LABEL};
    text-transform: uppercase;
    padding: 0 20px;
    margin: 14px 0 8px 0;
    opacity: 1.0;
}}

.mem-divider {{
    margin: 12px 20px;
    border: none;
    border-top: 1px solid {T.BORDER};
}}
"""


def _nav() -> str:
    return f"""
/* ── Workspace Navigation ──────────────────────────────────────────────── */

.mem-nav-item {{
    display: flex;
    align-items: center;
    padding: 7px 20px;
    margin: 2px 10px;
    font-family: {T.MONO};
    font-size: {T.SIZE_LABEL};
    color: {T.TEXT_SECONDARY};
    letter-spacing: {T.SPACING_MONO};
    text-transform: uppercase;
    border-radius: {T.RADIUS_MD};
    cursor: default;
    transition: all {T.TRANSITION_FAST};
    border-left: 2px solid transparent;
}}

.mem-nav-item:hover {{
    color: {T.TEXT_PRIMARY};
    background: {T.SURFACE_HOVER};
}}

.mem-nav-item.active {{
    color: {T.GREEN};
    background: rgba(0, 255, 102, 0.08);
    border-left: 2px solid {T.GREEN};
    text-shadow: {T.GLOW_SM};
    font-weight: {T.WEIGHT_MEDIUM};
}}

.mem-nav-prefix {{
    font-family: {T.MONO};
    color: {T.GREEN};
    margin-right: 8px;
    font-size: {T.SIZE_MONO_SM};
}}

.mem-nav-item-future {{
    display: flex;
    align-items: center;
    padding: 5px 20px;
    margin: 1px 10px;
    font-family: {T.MONO};
    font-size: {T.SIZE_CAPTION};
    color: {T.TEXT_SECONDARY};
    letter-spacing: {T.SPACING_MONO};
    text-transform: uppercase;
    opacity: 0.7;
}}
"""


def _glass_card() -> str:
    return f"""
/* ── Glass Cards ───────────────────────────────────────────────────────── */

.mem-glass-card {{
    background: {T.SURFACE_GLASS};
    backdrop-filter: blur(8px);
    -webkit-backdrop-filter: blur(8px);
    border: 1px solid {T.BORDER_GLASS};
    border-radius: {T.RADIUS_MD};
    padding: 12px 14px;
    margin: 0 20px;
    transition: border-color {T.TRANSITION_FAST}, box-shadow {T.TRANSITION_FAST};
}}

.mem-glass-card.mem-connected {{
    border-color: rgba(0, 255, 102, 0.3);
    box-shadow: {T.GLOW_SM};
}}

.mem-glass-card.mem-disconnected {{
    border-color: {T.BORDER};
    opacity: 0.7;
}}
"""


def _status() -> str:
    return f"""
/* ── Status Badges ─────────────────────────────────────────────────────── */

.mem-status-row {{
    display: flex;
    align-items: center;
    gap: 8px;
    margin-bottom: 2px;
}}

.mem-status-label {{
    font-family: {T.MONO};
    font-size: {T.SIZE_LABEL};
    font-weight: {T.WEIGHT_BOLD};
    letter-spacing: {T.SPACING_LABEL};
    text-transform: uppercase;
}}

.mem-status-sub {{
    font-family: {T.MONO};
    font-size: {T.SIZE_CAPTION};
    letter-spacing: {T.SPACING_MONO};
    text-transform: uppercase;
    margin-top: 2px;
    margin-left: 20px;
}}

.mem-dot {{
    font-size: 10px;
    line-height: 1;
}}

.mem-status-online .mem-dot {{ color: {T.ONLINE_COLOR}; }}
.mem-status-online .mem-status-label {{ color: {T.TEXT_PRIMARY}; }}
.mem-status-online .mem-status-sub {{ color: {T.GREEN_SOFT}; }}

.mem-status-offline .mem-dot {{ color: {T.OFFLINE_COLOR}; }}
.mem-status-offline .mem-status-label {{ color: {T.TEXT_SECONDARY}; }}
.mem-status-offline .mem-status-sub {{ color: {T.TEXT_MUTED}; }}
"""


def _thread() -> str:
    return f"""
/* ── Thread Status ─────────────────────────────────────────────────────── */

.mem-thread-container {{
    padding: 10px 20px 4px 20px;
}}

.mem-thread-label {{
    font-family: {T.MONO};
    font-size: {T.SIZE_CAPTION};
    color: {T.TEXT_SECONDARY};
    letter-spacing: {T.SPACING_LABEL};
    text-transform: uppercase;
    margin-bottom: 4px;
}}

.mem-thread-id {{
    font-family: {T.MONO};
    font-size: {T.SIZE_MONO_SM};
    color: {T.GREEN_SOFT};
    letter-spacing: {T.SPACING_MONO};
}}
"""


def _account() -> str:
    return f"""
/* ── Account Panel ─────────────────────────────────────────────────────── */

.mem-account-container {{
    padding: 8px 20px;
}}

.mem-account-row {{
    display: flex;
    align-items: center;
    gap: 8px;
    margin-bottom: 2px;
}}

.mem-account-icon {{
    color: {T.GREEN_SOFT};
    font-size: 11px;
}}

.mem-account-email {{
    font-family: {T.MONO};
    font-size: {T.SIZE_MONO_SM};
    color: {T.TEXT_PRIMARY};
    letter-spacing: {T.SPACING_MONO};
}}

.mem-account-status {{
    font-family: {T.MONO};
    font-size: {T.SIZE_CAPTION};
    color: {T.GREEN_SOFT};
    letter-spacing: {T.SPACING_LABEL};
    text-transform: uppercase;
    margin-left: 18px;
}}
"""


def _logout_button() -> str:
    return f"""
/* ── Logout Button ─────────────────────────────────────────────────────── */

.mem-logout-container {{
    padding: 8px 20px 16px 20px;
}}

.mem-logout-container [data-testid="stButton"] button {{
    background: transparent !important;
    border: 1px solid {T.BORDER} !important;
    color: {T.TEXT_MUTED} !important;
    box-shadow: none !important;
    border-radius: {T.RADIUS_SM} !important;
    font-family: {T.MONO} !important;
    font-size: {T.SIZE_CAPTION} !important;
    letter-spacing: {T.SPACING_LABEL} !important;
    text-transform: uppercase !important;
    padding: 4px 14px !important;
    transition: all {T.TRANSITION_FAST} !important;
    width: auto !important;
}}

.mem-logout-container [data-testid="stButton"] button:hover {{
    border-color: {T.BORDER_STRONG} !important;
    color: {T.TEXT_SECONDARY} !important;
    box-shadow: {T.GLOW_SM} !important;
}}
"""


def _settings() -> str:
    return f"""
/* ── Settings Panel ────────────────────────────────────────────────────── */

.mem-settings-row {{
    margin: 4px 0 10px 0;
}}

.mem-settings-key {{
    font-family: {T.MONO};
    font-size: {T.SIZE_CAPTION};
    color: {T.TEXT_SECONDARY};
    letter-spacing: {T.SPACING_LABEL};
    text-transform: uppercase;
    margin-bottom: 3px;
}}

.mem-settings-value {{
    font-family: {T.MONO};
    font-size: {T.SIZE_MONO_SM};
    color: {T.TEXT_SECONDARY};
    letter-spacing: {T.SPACING_MONO};
}}

/* Text input inside settings */
.mem-settings-area .stTextInput input {{
    background: {T.SURFACE} !important;
    color: {T.TEXT_PRIMARY} !important;
    border: 1px solid {T.BORDER} !important;
    border-radius: {T.RADIUS_SM} !important;
    font-family: {T.MONO} !important;
    font-size: {T.SIZE_MONO_SM} !important;
    caret-color: {T.GREEN};
}}

.mem-settings-area .stTextInput input:focus {{
    border-color: {T.BORDER_STRONG} !important;
    box-shadow: {T.GLOW_SM} !important;
    outline: none !important;
}}

.mem-settings-area label {{
    font-family: {T.MONO} !important;
    font-size: {T.SIZE_CAPTION} !important;
    color: {T.TEXT_MUTED} !important;
    letter-spacing: {T.SPACING_LABEL} !important;
    text-transform: uppercase !important;
}}
"""


def _chat() -> str:
    return f"""
/* ── Chat Shell ────────────────────────────────────────────────────────── */

.mem-chat-header {{
    font-family: {T.MONO};
    font-size: {T.SIZE_LABEL};
    color: {T.GREEN_SOFT};
    letter-spacing: {T.SPACING_LABEL};
    text-transform: uppercase;
    padding: 0 0 12px 0;
    border-bottom: 1px solid {T.BORDER};
    margin-bottom: 20px;
}}

.mem-chat-header-prefix {{
    color: {T.GREEN};
    margin-right: 6px;
}}

/* ── Chat Messages ──────────────────────────────────────────────────────── */

.stChatMessage {{
    background: transparent !important;
    padding: 0 !important;
    margin: 0 !important;
}}

.stChatMessage [data-testid="chatAvatarIcon"] {{
    display: none !important;
}}

.stChatMessage [data-testid="stChatMessageContent"] {{
    background: transparent !important;
    border: none !important;
    padding: 0 !important;
    color: {T.TEXT_PRIMARY} !important;
    width: 100% !important;
}}

/* ── Terminal Message Cards ─────────────────────────────────────────────── */

.mem-message {{
    background: {T.SURFACE_GLASS};
    border: 1px solid {T.BORDER};
    border-radius: {T.RADIUS_MD};
    padding: 14px 18px;
    margin: 8px 0;
    transition: border-color {T.TRANSITION_FAST};
    animation: mem-fade-in 0.2s ease;
}}

.mem-message:hover {{
    border-color: {T.BORDER_GLASS};
}}

.mem-message-user {{
    border-left: 2px solid {T.GREEN};
    background: rgba(0, 255, 102, 0.04);
}}

.mem-message-assistant {{
    border-left: 2px solid {T.GREEN_DIM};
    background: {T.SURFACE_GLASS};
}}

.mem-message-role {{
    font-family: {T.MONO};
    font-size: {T.SIZE_CAPTION};
    font-weight: {T.WEIGHT_BOLD};
    letter-spacing: {T.SPACING_LABEL};
    text-transform: uppercase;
    margin-bottom: 8px;
    display: flex;
    align-items: center;
    gap: 6px;
}}

.mem-message-user .mem-message-role {{
    color: {T.GREEN};
}}

.mem-message-assistant .mem-message-role {{
    color: {T.TEXT_SECONDARY};
}}

.mem-message-role-dot {{
    font-size: 8px;
}}

.mem-message-body {{
    font-family: {T.BODY};
    font-size: {T.SIZE_BODY};
    color: {T.TEXT_PRIMARY};
    line-height: 1.6;
}}

.mem-message-prefix {{
    font-family: {T.MONO};
    color: {T.TEXT_MUTED};
    margin-right: 6px;
    font-size: {T.SIZE_MONO_SM};
}}

/* ── Thinking Indicator ─────────────────────────────────────────────────── */

.mem-thinking {{
    background: {T.SURFACE_GLASS};
    border: 1px solid {T.BORDER};
    border-left: 2px solid {T.GREEN_DIM};
    border-radius: {T.RADIUS_MD};
    padding: 12px 18px;
    margin: 8px 0;
    font-family: {T.MONO};
    font-size: {T.SIZE_LABEL};
    color: {T.TEXT_SECONDARY};
    letter-spacing: {T.SPACING_MONO};
}}

.mem-thinking-line {{
    margin: 2px 0;
}}

.mem-thinking-prefix {{
    color: {T.GREEN_DIM};
    margin-right: 6px;
}}

/* ── Memory Context Panel ───────────────────────────────────────────────── */

.mem-memory-context {{
    background: rgba(0, 90, 38, 0.12);
    border: 1px solid rgba(0, 255, 102, 0.15);
    border-radius: {T.RADIUS_MD};
    padding: 12px 18px;
    margin: 8px 0;
}}

.mem-memory-context-header {{
    font-family: {T.MONO};
    font-size: {T.SIZE_CAPTION};
    color: {T.GREEN_SOFT};
    letter-spacing: {T.SPACING_LABEL};
    text-transform: uppercase;
    margin-bottom: 8px;
}}

.mem-memory-context-count {{
    color: {T.GREEN};
    font-weight: {T.WEIGHT_BOLD};
}}

.mem-memory-context-item {{
    font-family: {T.MONO};
    font-size: {T.SIZE_MONO_SM};
    color: {T.TEXT_SECONDARY};
    margin: 3px 0;
    padding-left: 4px;
}}

.mem-memory-context-prefix {{
    color: {T.TEXT_MUTED};
    margin-right: 6px;
}}

/* ── Chat Input ─────────────────────────────────────────────────────────── */

.stChatInput {{
    position: fixed;
    bottom: 20px;
    left: 50%;
    transform: translateX(-50%);
    width: min(95%, 1200px) !important;
    z-index: 1000;
    background: transparent;
}}

.stChatInput > div {{
    min-height: 46px !important;
    max-height: 46px !important;
    display: flex !important;
    align-items: center !important;
    background: linear-gradient(100deg, rgba(8, 32, 14, 0.78), rgba(4, 18, 8, 0.72)) !important;
    backdrop-filter: blur(22px) saturate(125%) !important;
    border: 1px solid rgba(0, 255, 102, 0.22) !important;
    border-radius: 999px !important;
    padding: 4px 5px 4px 18px !important;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.08), 0 14px 36px rgba(0, 24, 10, 0.32) !important;
    transition: all {T.TRANSITION_MED} !important;
}}

.stChatInput > div:focus-within {{
    border-color: rgba(0, 255, 102, 0.42) !important;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.10), 0 0 0 1px rgba(0, 255, 102, 0.12), 0 14px 36px rgba(0, 24, 10, 0.38) !important;
}}

.stChatInput > div::before {{
    content: ">";
    flex: 0 0 auto;
    width: auto;
    height: auto;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    margin-right: 10px;
    border-radius: 0;
    background: transparent;
    color: {T.GREEN};
    font-family: {T.MONO};
    font-size: 0.9rem;
    font-weight: {T.WEIGHT_MEDIUM};
    line-height: 1;
    box-shadow: none;
}}

.stChatInput textarea, .stChatInput input {{
    color: {T.TEXT_PRIMARY} !important;
    font-family: {T.MONO} !important;
    font-size: {T.SIZE_BODY} !important;
    font-weight: {T.WEIGHT_REGULAR} !important;
    caret-color: {T.GREEN} !important;
    background: transparent !important;
    min-height: 28px !important;
    max-height: 28px !important;
    padding: 0 !important;
    line-height: 28px !important;
    resize: none !important;
}}

.stChatInput textarea::placeholder, .stChatInput input::placeholder {{
    color: rgba(106, 170, 106, 0.72) !important;
    font-family: {T.MONO} !important;
    opacity: 1 !important;
}}

.stChatInput button {{
    width: 44px !important;
    height: 36px !important;
    min-width: 44px !important;
    margin-left: 6px !important;
    padding: 0 !important;
    border: 1px solid rgba(0, 255, 102, 0.16) !important;
    border-radius: 999px !important;
    background: rgba(10, 42, 18, 0.82) !important;
    color: {T.TEXT_PRIMARY} !important;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.06) !important;
    transition: background {T.TRANSITION_FAST}, border-color {T.TRANSITION_FAST}, transform {T.TRANSITION_FAST} !important;
}}

.stChatInput button:hover {{
    background: rgba(16, 58, 26, 0.92) !important;
    border-color: rgba(0, 255, 102, 0.32) !important;
    color: {T.GREEN} !important;
    transform: scale(1.03);
}}

.stChatInput button svg {{
    width: 15px !important;
    height: 15px !important;
    fill: currentColor !important;
}}

@media (max-width: 700px) {{
    .stChatInput {{ width: calc(100% - 24px) !important; bottom: 14px; }}
    .stChatInput > div {{ min-height: 42px !important; max-height: 42px !important; padding-left: 14px !important; }}
    .stChatInput > div::before {{ margin-right: 8px; font-size: 0.82rem; }}
    .stChatInput textarea, .stChatInput input {{ font-size: 0.82rem !important; }}
    .stChatInput button {{ width: 40px !important; height: 32px !important; min-width: 40px !important; }}
}}

/* ── Hero / Landing Section ─────────────────────────────────────────────── */

.mem-hero {{
    text-align: center;
    padding: 0 0 2rem 0;
    max-width: 80%;
    margin: 0 auto;
}}

.mem-hero-icon {{
    font-size: 2.5rem;
    margin-bottom: 20px;
    text-shadow: 0 0 20px rgba(0, 255, 102, 0.5);
}}

.mem-hero-title {{
    font-family: {T.DISPLAY};
    font-size: 2.8rem;
    font-weight: {T.WEIGHT_BOLD};
    color: {T.TEXT_PRIMARY};
    margin-bottom: 10px;
    letter-spacing: {T.SPACING_DISPLAY};
}}

.mem-hero-accent {{
    color: {T.GREEN};
    text-shadow: 0 0 16px rgba(0, 255, 102, 0.4);
}}

.mem-hero-subtitle {{
    font-family: {T.MONO};
    font-size: {T.SIZE_BODY};
    color: {T.TEXT_SECONDARY};
    letter-spacing: {T.SPACING_MONO};
}}

/* Hero Cards */
/* Cap + center the row so the inset is symmetric on both sides */
[data-testid="stHorizontalBlock"]:has(.mem-hero-card) {{
    max-width: 80%;
    margin: 0 auto;
}}

[data-testid="stColumn"]:has(.mem-hero-card) {{
    padding: 0 6px;
}}

.mem-hero-card {{
    background: {T.SURFACE_GLASS};
    backdrop-filter: blur(8px);
    border: 1px solid {T.BORDER};
    border-radius: {T.RADIUS_MD};
    padding: 10px 12px;
    transition: all {T.TRANSITION_MED};
    cursor: default;
}}

.mem-hero-card:hover {{
    border-color: {T.BORDER_GLASS};
    box-shadow: {T.GLOW_SM};
    transform: translateY(-3px);
}}

.mem-hero-card-icon {{
    font-size: 1.25rem;
    line-height: 1;
    margin-bottom: 6px;
    color: {T.GREEN};
    text-shadow: {T.GLOW_SM};
}}

.mem-hero-card-title {{
    font-family: {T.MONO};
    font-size: {T.SIZE_LABEL};
    font-weight: {T.WEIGHT_BOLD};
    color: {T.GREEN_SOFT};
    letter-spacing: {T.SPACING_LABEL};
    text-transform: uppercase;
    margin-bottom: 5px;
}}

.mem-hero-card-desc {{
    font-family: {T.BODY};
    font-size: {T.SIZE_CAPTION};
    color: {T.TEXT_SECONDARY};
    line-height: 1.4;
}}

/* ── Compact Chat Header ─────────────────────────────────────────────────── */

.mem-chat-active-header {{
    display: flex;
    align-items: center;
    gap: 10px;
    padding-bottom: 12px;
    border-bottom: 1px solid {T.BORDER};
    margin-bottom: 16px;
}}

.mem-chat-active-title {{
    font-family: {T.MONO};
    font-size: {T.SIZE_LABEL};
    color: {T.TEXT_SECONDARY};
    letter-spacing: {T.SPACING_LABEL};
    text-transform: uppercase;
    flex: 1;
}}

/* Clear button inside chat header */
.mem-clear-btn-container [data-testid="stButton"] button {{
    background: transparent !important;
    border: 1px solid {T.BORDER} !important;
    color: {T.TEXT_MUTED} !important;
    border-radius: {T.RADIUS_SM} !important;
    font-family: {T.MONO} !important;
    font-size: {T.SIZE_CAPTION} !important;
    letter-spacing: {T.SPACING_LABEL} !important;
    text-transform: uppercase !important;
    padding: 3px 10px !important;
    transition: all {T.TRANSITION_FAST} !important;
}}

.mem-clear-btn-container [data-testid="stButton"] button:hover {{
    border-color: {T.BORDER_STRONG} !important;
    color: {T.TEXT_SECONDARY} !important;
}}

/* ── Scrollbar ──────────────────────────────────────────────────────────── */

::-webkit-scrollbar {{
    width: 6px;
    height: 6px;
}}

::-webkit-scrollbar-track {{
    background: {T.BACKGROUND};
}}

::-webkit-scrollbar-thumb {{
    background: {T.GREEN_DIM};
    border-radius: 3px;
}}

::-webkit-scrollbar-thumb:hover {{
    background: {T.GREEN_SOFT};
}}

/* ── Text Input (sidebar) ───────────────────────────────────────────────── */

.stTextInput input[type="password"],
.stTextInput input[type="text"] {{
    background: {T.SURFACE} !important;
    color: {T.TEXT_PRIMARY} !important;
    border: 1px solid {T.BORDER} !important;
    border-radius: {T.RADIUS_SM} !important;
    font-family: {T.MONO} !important;
    font-size: {T.SIZE_MONO_SM} !important;
    caret-color: {T.GREEN} !important;
}}

.stTextInput input:focus {{
    border-color: {T.BORDER_STRONG} !important;
    box-shadow: {T.GLOW_SM} !important;
}}

/* ── Alert/Info override ────────────────────────────────────────────────── */

.stAlert {{
    background: {T.SURFACE_GLASS} !important;
    border: 1px solid {T.BORDER} !important;
    border-radius: {T.RADIUS_MD} !important;
    font-family: {T.MONO} !important;
    font-size: {T.SIZE_LABEL} !important;
    color: {T.TEXT_SECONDARY} !important;
}}
"""


def build_full_css() -> str:
    """Build and return the complete stylesheet."""
    return (
        _base_reset()
        + _typography()
        + _sidebar()
        + _brand()
        + _section()
        + _nav()
        + _glass_card()
        + _status()
        + _thread()
        + _account()
        + _logout_button()
        + _settings()
        + _chat()
        + all_effects_css()
    )
