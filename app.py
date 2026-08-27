# Import necessary libraries
import json
import os
import re
from autogen import UserProxyAgent
from zep_cloud.client import Zep
from llm_config import config_list
from prompt import agent_system_message
from agent import ZepConversableAgent
from auth import (
    AuthCallbackError,
    AuthConfigurationError,
    AuthService,
    load_auth_config,
)
from auth.persistent import (
    COOKIE_NAME,
    DEFAULT_DEVICE_DIR,
    DeviceAuthStorage,
    cleanup_stale_devices,
    valid_device_id,
)
from memory import (
    UserContext,
    build_thread_id,
    ensure_thread,
    ensure_zep_user,
    get_app_user_id,
)
from ui.auth import render_authenticated_sidebar, render_login
import streamlit as st
import streamlit.components.v1 as components
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# Auth session persistence: browser cookie -> per-device storage file.
_DEVICE_COOKIE_MAX_AGE = 30 * 24 * 60 * 60
# UI keys mirrored into the device file so a page refresh restores the
# working state (conversation, thread binding, Zep connection) instead of
# dropping the user back to the start.
_PERSISTED_UI_KEYS = (
    "messages",
    "user_context",
    "chat_initialized",
    "zep_api_key",
)

def local_css(file_name):
    with open(file_name) as f:
        st.markdown(f'<style>{f.read()}</style>', unsafe_allow_html=True)


# Define zep as a global variable to be initialized later
zep = None


def initialize_zep_client(api_key):
    """Initialize the Zep client with the provided API key."""
    global zep
    try:
        zep = Zep(api_key=api_key)
        return True
    except Exception as e:
        st.error(f"Failed to initialize Zep Client: {e}")
        return False


def _merge_streamlit_secrets():
    """Surface `.streamlit/secrets.toml` entries as environment variables
    without overriding values already set in the real environment."""
    try:
        secrets = st.secrets
        for key in secrets:
            value = secrets[key]
            if isinstance(value, str) and not os.getenv(key):
                os.environ[key] = value
    except Exception:
        # No secrets file (or unsupported backend) - environment stays as-is.
        pass


def _device_cookie_value():
    """Read + validate the device identifier cookie (browser-scoped)."""
    try:
        raw = st.context.cookies
        value = raw.get(COOKIE_NAME) if hasattr(raw, "get") else None
    except Exception:
        return None
    return value if valid_device_id(value) else None


def build_auth_storage():
    """Storage that survives page refreshes.

    The Supabase session is mirrored to a per-device file identified by an
    unguessable browser cookie, so a reload restores the SAME session instead
    of dropping authentication. Browsers without the cookie share nothing.
    """
    cleanup_stale_devices(DEFAULT_DEVICE_DIR)
    storage = DeviceAuthStorage(
        st.session_state,
        device_id=_device_cookie_value(),
        extra_keys=_PERSISTED_UI_KEYS,
    )
    st.session_state["_auth_storage"] = storage
    return storage


def build_auth_service():
    """Construct auth service with refresh-safe, per-browser storage."""
    _merge_streamlit_secrets()
    return AuthService(load_auth_config(), storage=build_auth_storage())


def _set_device_cookie(value: str) -> None:
    components.html(
        "<script>document.cookie="
        + json.dumps(
            f"{COOKIE_NAME}={value}; Path=/; "
            f"Max-Age={_DEVICE_COOKIE_MAX_AGE}; SameSite=Lax"
        )
        + ";</script>",
        height=0,
    )


def _clear_device_cookie() -> None:
    components.html(
        "<script>document.cookie="
        + json.dumps(f"{COOKIE_NAME}=; Path=/; Max-Age=0; SameSite=Lax")
        + ";</script>",
        height=0,
    )


def handle_auth_callback(auth_service):
    """Consume the magic-link redirect BEFORE any login/authenticated UI.

    The configured mail template produces the only accepted callback shape:
        ?token_hash=...&type=email
    """
    qp = st.query_params
    keys_present = [k for k in ("token_hash", "error") if k in qp]
    _debug(f"callback check - detected params: {keys_present or 'none'}")

    if not keys_present:
        return

    try:
        auth_service.resolve_callback(dict(qp))
    except AuthCallbackError as exc:
        st.query_params.clear()
        st.error(str(exc))
        return

    st.query_params.clear()

    # First successful sign-in on this browser: mint its device identity,
    # persist the fresh session and hand back the identifying cookie so
    # future refreshes restore it transparently.
    storage = st.session_state.get("_auth_storage")
    if storage is not None and storage.device_id is None:
        _set_device_cookie(storage.ensure_device())

    st.rerun()


def _debug(message: str) -> None:
    """Visible diagnostics for auth flows; enable with AUTH_DEBUG=1."""
    if os.getenv("AUTH_DEBUG", "").strip().lower() in ("1", "true", "yes"):
        st.sidebar.info(f"AUTH-DEBUG: {message}")


def logout_cleanup():
    """Clear all application session state tied to the previous identity."""
    storage = st.session_state.get("_auth_storage")
    for key in (
        "user_context",
        "messages",
        "chat_initialized",
        "auth_user",
        "auth_check_email",
        "auth_email_input",
    ):
        st.session_state.pop(key, None)
    if storage is not None:
        # Remove the persisted device file so a refresh cannot resurrect
        # the logged-out identity, then expire the identifying cookie.
        storage.wipe_device()
    _clear_device_cookie()


def friendly_display_name(auth_user):
    """A human-friendly greeting name derived from the verified email only."""
    local = (auth_user.email or "").partition("@")[0]
    stem = re.split(r"[^a-zA-Z]+", local)[0] if local else ""
    return stem.capitalize() if stem else "there"


def ensure_memory_identity(zep_client, auth_user):
    """Bind the authenticated user to stable Zep identity + conversation thread."""
    cached = st.session_state.get("user_context")
    if cached:
        # Restored after a refresh (or same-run cache): the thread binding is
        # already valid, so the chat must never stall waiting for init.
        st.session_state.chat_initialized = True
        return cached

    app_user_id = get_app_user_id(auth_user)
    thread_id = build_thread_id()

    try:
        with st.spinner("Preparing your private memory space..."):
            ensure_zep_user(
                zep_client,
                app_user_id=app_user_id,
                email=auth_user.email or None,
            )
            ensure_thread(
                zep_client, user_id=app_user_id, thread_id=thread_id
            )
    except Exception as e:
        error_str = str(e).lower()
        if "unauthorized" in error_str or "401" in error_str:
            st.error(
                "**Zep API Key Unauthorized (401)**: The provided API key is "
                "invalid or has expired. Please check your `.env` file or enter "
                "a new key in the sidebar."
            )
        else:
            st.error(f"Failed to prepare your memory session: {e}")
        return None

    context = UserContext(user_id=app_user_id, thread_id=thread_id)
    st.session_state.user_context = context
    st.session_state.chat_initialized = True
    if not st.session_state.get("messages"):
        st.session_state.messages = [
            {
                "role": "assistant",
                "content": "Welcome! 😊 How can I assist you today?",
            }
        ]
    return context


def create_agents(zep_client, context):
    """Create and configure the conversational agents."""
    # Create the autogen agent with Zep memory
    agent = ZepConversableAgent(
        name="ZEP AGENT",
        system_message=agent_system_message,
        llm_config={"config_list": config_list},
        zep_client=zep_client,
        context=context,
        min_fact_rating=0.7,
        function_map=None,
        human_input_mode="NEVER",
    )

    # Create UserProxy agent
    user = UserProxyAgent(
        name="UserProxy",
        human_input_mode="NEVER",
        max_consecutive_auto_reply=0,
        code_execution_config=False,
        llm_config=False,
    )

    return agent, user


def handle_conversations(agent, user, prompt):
    """Process user input and generate assistant response."""
    # Add user message to display
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    # Append /no_think token for the backend processing
    prompt_with_token = f"{prompt} /no_think"

    # Identify the speaker from the VERIFIED account (never client-supplied).
    # TEMPORARY: Use default name for UI testing
    auth_user = st.session_state.get("auth_user")
    display_name = "ANKAN"
    # if auth_user and auth_user.email:
    #     display_name = auth_user.email.partition("@")[0].upper()

    # Persist user message and update system message with facts
    agent._zep_persist_user_message(prompt, user_name=display_name or None)
    agent._zep_fetch_and_update_system_message(query=prompt)

    # Generate and display response
    with st.chat_message("assistant"):
        message_placeholder = st.empty()
        message_placeholder.markdown("Thinking...")

        try:
            # Initiate chat with single turn
            user.initiate_chat(
                recipient=agent,
                message=prompt_with_token,
                max_turns=1,
                clear_history=False,
            )

            # Extract response from agent
            full_response = user.last_message(agent).get("content", "...")

            if not full_response or full_response == "...":
                full_response = "Sorry, I couldn't generate a response."

            # Remove <think> </think> tags from the response
            clean_response = re.sub(r'<think>.*?</think>', '', full_response, flags=re.DOTALL).strip()

            # Display the response
            message_placeholder.markdown(clean_response)

            # Add assistant response to display history
            st.session_state.messages.append(
                {"role": "assistant", "content": clean_response}
            )

        # Handle any exceptions during chat
        except Exception as e:
            error_message = f"Error during chat: {e}"
            raise RuntimeError(error_message) from e


def main():
    """Main application entry point."""
    global zep

    # Set page configuration
    st.set_page_config(
        page_title="Zep Memory Agent",
        page_icon="🧠",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    # Load Custom CSS
    local_css("styles.css")

    # Custom Font Injection (Outfit and Inter)
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Outfit:wght@500;600;700&display=swap');
        </style>
        """,
        unsafe_allow_html=True
    )

    # ------------------------------------------------------------------
    # Authentication gate - nothing application-specific runs before this.
    # TEMPORARILY DISABLED FOR UI TESTING
    # ------------------------------------------------------------------
    # try:
    #     auth_service = build_auth_service()
    # except AuthConfigurationError:
    #     st.error("Authentication is temporarily unavailable.")
    #     st.info(
    #         "Missing SUPABASE_URL / SUPABASE_ANON_KEY configuration. "
    #         "Add them to your `.env` or `.streamlit/secrets.toml`."
    #     )
    #     st.stop()

    # handle_auth_callback(auth_service)

    # auth_user = auth_service.get_current_user()
    # if auth_user is None:
    #     _debug("no session found - rendering login")
    #     render_login(auth_service)
    #     st.stop()

    # _debug(f"authenticated as {auth_user.masked_email}")
    # st.session_state.auth_user = auth_user

    # TEMPORARY: Default user for UI testing
    class DefaultUser:
        def __init__(self):
            self.id = "default_user_ankan"
            self.email = "ankan@example.com"
            self.masked_email = "a***@example.com"

    auth_user = DefaultUser()
    st.session_state.auth_user = auth_user

    # Determine state for UI
    is_chat_started = len(st.session_state.get("messages", [])) > 1

    # Greeting name from the verified account only
    # TEMPORARY: Use default name for UI testing
    # user_name = friendly_display_name(auth_user)
    user_name = "Ankan"

    # Main Hero Section (Shown only when no active chat history besides welcome)
    if not is_chat_started:
        st.markdown(f"""
            <div style="text-align: center; padding-top: 5vh; padding-bottom: 2rem;">
                <div style="
                    width: 80px;
                    height: 80px;
                    border-radius: 50%;
                    background: linear-gradient(135deg, #a5b4fc 0%, #6366f1 100%);
                    margin: 0 auto 20px auto;
                    display: flex;
                    align-items: center;
                    justify-content: center;
                    box-shadow: 0 0 20px rgba(99, 102, 241, 0.3);
                ">
                    <span style="font-size: 40px;">🔮</span>
                </div>
                <h1 style="font-size: 3.5rem; margin-bottom: 10px;">
                    Good Evening, <span class="gradient-text">{user_name}.</span>
                </h1>
                <p style="font-size: 1.2rem; color: #a1a1aa;">
                    Can I help you with anything?
                </p>
            </div>
        """, unsafe_allow_html=True)

        # Action Cards Grid
        c1, c2, c3 = st.columns(3)
        with c1:
            st.markdown("""
                <div class="hero-card">
                    <div class="hero-title">🔮 Memories</div>
                    <div class="hero-desc">Review your long-term memories and facts stored by Zep.</div>
                </div>
            """, unsafe_allow_html=True)
        with c2:
            st.markdown("""
                <div class="hero-card">
                    <div class="hero-title">🧠 Knowledge</div>
                    <div class="hero-desc">Access your personalized knowledge graph and insights.</div>
                </div>
            """, unsafe_allow_html=True)
        with c3:
            st.markdown("""
                <div class="hero-card">
                    <div class="hero-title">⚡ Actions</div>
                    <div class="hero-desc">Run complex workflows or retrieve specific information.</div>
                </div>
            """, unsafe_allow_html=True)

        st.markdown("<br><br>", unsafe_allow_html=True)
    else:
        # Compact Header when chat is active
        with st.container():
            col1, col2 = st.columns([6, 1])
            with col1:
                st.markdown('<h3 style="margin: 0; padding-top: 10px;">🧠 Zep Memory Agent</h3>', unsafe_allow_html=True)
            with col2:
                if st.button("Clear ↺", key="clear_chat"):
                    st.session_state.messages = []
                    st.rerun()
            st.divider()

    # Sidebar for authentication status, Zep key and controls
    with st.sidebar:
        # Branding section
        st.markdown('<div class="sidebar-branding-title">Mem AssUI</div>', unsafe_allow_html=True)
        st.markdown('<div class="sidebar-branding-subtitle">Memory-Augmented AI</div>', unsafe_allow_html=True)
        
        # Divider after branding
        st.markdown('<hr class="sidebar-divider">', unsafe_allow_html=True)
        
        # WORKSPACE Section
        st.markdown('<div class="sidebar-section-label">WORKSPACE</div>', unsafe_allow_html=True)
        st.markdown('<div class="sidebar-nav-item active"><span class="sidebar-nav-item-icon">●</span> Chat</div>', unsafe_allow_html=True)
        st.markdown('<div class="sidebar-nav-item"><span class="sidebar-nav-item-icon">○</span> Memories</div>', unsafe_allow_html=True)
        st.markdown('<div class="sidebar-nav-item"><span class="sidebar-nav-item-icon">○</span> Knowledge</div>', unsafe_allow_html=True)
        st.markdown('<div class="sidebar-nav-item"><span class="sidebar-nav-item-icon">○</span> Actions</div>', unsafe_allow_html=True)
        
        st.markdown('<hr class="sidebar-divider">', unsafe_allow_html=True)
        
        # Use session state to persist API key early so we can initialize Zep before rendering the MEMORY section
        if "zep_api_key" not in st.session_state:
            # First priority: Environment variable, Second: Session state
            st.session_state.zep_api_key = os.getenv("ZEP_API_KEY", "")
            
        # Initialize Zep early if key is present but zep is None
        current_key = st.session_state.zep_api_key
        if current_key and zep is None:
            initialize_zep_client(current_key)
            
        # Context may not exist until ensure_memory_identity is called in the main flow, 
        # but we can get it from session state
        context = st.session_state.get("user_context")
            
        # MEMORY Section
        st.markdown('<div class="sidebar-section-label">MEMORY</div>', unsafe_allow_html=True)
        if zep is not None:
            st.markdown('<div class="sidebar-memory-status">● Zep Cloud</div>', unsafe_allow_html=True)
            st.markdown('<div class="sidebar-memory-subtitle">Connected</div>', unsafe_allow_html=True)
        else:
            st.markdown('<div class="sidebar-memory-status">○ Zep Cloud</div>', unsafe_allow_html=True)
            st.markdown('<div class="sidebar-memory-subtitle">Not connected</div>', unsafe_allow_html=True)
            
        if context:
            st.markdown('<div class="sidebar-thread-label">Current conversation</div>', unsafe_allow_html=True)
            st.markdown(f'<div class="sidebar-thread-id">thread:{context.thread_id[:8]}...</div>', unsafe_allow_html=True)
            
        st.markdown('<hr class="sidebar-divider">', unsafe_allow_html=True)
        
        # ACCOUNT Section
        st.markdown('<div class="sidebar-section-label">ACCOUNT</div>', unsafe_allow_html=True)
        st.markdown(f'''
            <div class="sidebar-account-section">
                <div class="sidebar-account-icon">👤</div>
                <div class="sidebar-account-details">
                    <div class="sidebar-account-email">{auth_user.masked_email}</div>
                    <div class="sidebar-account-status">Signed in</div>
                </div>
            </div>
        ''', unsafe_allow_html=True)
        
        # TEMPORARILY DISABLED FOR UI TESTING
        # if render_authenticated_sidebar(auth_user):
        #     auth_service.logout()
        #     logout_cleanup()
        #     st.rerun()
        
        st.markdown('<div class="sidebar-logout-btn-container">', unsafe_allow_html=True)
        # Logout button (for UI testing only)
        if st.button("Logout", key="sidebar_logout"):
            # For UI testing, just rerun without actual logout
            st.rerun()
        st.markdown('</div>', unsafe_allow_html=True)
        
        # Flexible spacer replaced by CSS auto margin or just letting elements flow natively
        # since Settings is at the bottom, we can just put it there.
        
        # Settings Expander
        with st.expander("⚙ Settings & Stats"):
            st.markdown('<div class="sidebar-section-label" style="margin-top: 8px;">AI & MEMORY</div>', unsafe_allow_html=True)
            if zep is not None:
                st.markdown('<div style="font-size: 13px; color: #e2e8f0; margin: 0 20px 12px 20px;">✓ Connected to Zep Cloud</div>', unsafe_allow_html=True)
            else:
                st.markdown('<div style="font-size: 13px; color: #a1a1aa; margin: 0 20px 12px 20px;">○ Zep Cloud not connected</div>', unsafe_allow_html=True)
                
            api_key = st.text_input(
                "Zep API Key",
                type="password",
                value=st.session_state.zep_api_key,
                label_visibility="collapsed",
            )
            
            # Check for API key updates
            if api_key != st.session_state.zep_api_key:
                if initialize_zep_client(api_key):
                    st.session_state.zep_api_key = api_key
                    st.rerun()
            
            # Memory Statistics
            st.markdown('<div class="sidebar-section-label">MEMORY STATS</div>', unsafe_allow_html=True)
            messages_count = len(st.session_state.get("messages", []))
            st.markdown(f'<div style="font-size: 12px; color: #a1a1aa; margin: 0 20px 2px 20px;">Messages in session</div>', unsafe_allow_html=True)
            st.markdown(f'<div style="font-size: 14px; color: #e2e8f0; margin: 0 20px 12px 20px; font-weight: 600;">{messages_count}</div>', unsafe_allow_html=True)
            
            # Quick Actions
            st.markdown('<div class="sidebar-section-label">QUICK ACTIONS</div>', unsafe_allow_html=True)
            col1, col2 = st.columns(2)
            with col1:
                if st.button("🗑️ Clear Chat", key="clear_chat_sidebar", use_container_width=True):
                    st.session_state.messages = []
                    st.rerun()
            with col2:
                if st.button("🔄 New Thread", key="new_thread_sidebar", use_container_width=True):
                    if "user_context" in st.session_state:
                        del st.session_state.user_context
                    st.session_state.messages = []
                    st.session_state.chat_initialized = False
                    st.rerun()
                    
            if context:
                st.markdown('<br><div class="sidebar-section-label">CONVERSATION</div>', unsafe_allow_html=True)
                st.markdown('<div style="font-size: 12px; color: #a1a1aa; margin: 0 20px 2px 20px;">Current thread</div>', unsafe_allow_html=True)
                st.markdown(f'<div style="font-size: 12px; color: #e2e8f0; margin: 0 20px 0 20px; font-family: \'Monaco\', \'Consolas\', monospace;">thread:{context.thread_id[:8]}...</div>', unsafe_allow_html=True)
                
            st.markdown('<br><div class="sidebar-section-label">ACCOUNT</div>', unsafe_allow_html=True)
            st.markdown(f'<div style="font-size: 13px; color: #e2e8f0; margin: 0 20px 2px 20px;">{auth_user.masked_email}</div>', unsafe_allow_html=True)
            st.markdown('<div style="font-size: 11px; color: #a1a1aa; margin: 0 20px 12px 20px;">Signed in</div>', unsafe_allow_html=True)

    # Main chat interface
    if zep is not None:
        # Bind authenticated identity -> Zep user/thread (stable, isolated).
        context = ensure_memory_identity(zep, auth_user)
        if context is None:
            return

        if not st.session_state.get("chat_initialized", False):
            st.stop()

        agent, proxy = create_agents(zep, context)
        if not agent or not proxy:
            st.error(
                "Failed to create agents. Please check your autogen configuration."
            )
            return

        # Display chat history
        for message in st.session_state.messages:
            with st.chat_message(message["role"]):
                st.markdown(message["content"])

        # Handle user input
        if prompt := st.chat_input("How are you feeling today?"):
            handle_conversations(agent, proxy, prompt)
    else:
        st.markdown("<br>", unsafe_allow_html=True)
        st.info(
            "Please add your Zep API key in the sidebar to begin chatting 💬"
        )


# Run the Streamlit app
if __name__ == "__main__":
    main()
