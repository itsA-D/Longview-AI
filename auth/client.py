"""Supabase client construction.

Owns creation/configuration of the provider client. Contains no Zep,
agent, Streamlit, or chat logic. The application injects a storage adapter
scoped to one Streamlit browser session; this module never chooses a shared
server-side token store.
"""

from supabase import Client, ClientOptions, create_client

from auth.config import AuthConfig
from auth.session import SessionAuthStorage

_TOKEN_HASH_FLOW = "implicit"


def get_supabase_client(config: AuthConfig, storage=None) -> Client:
    """Create a client for the server-readable token-hash magic-link flow."""
    if storage is None:
        # A non-persistent fallback is intentionally safer than a shared file.
        storage = SessionAuthStorage({})

    options = ClientOptions(
        flow_type=_TOKEN_HASH_FLOW,
        storage=storage,
        # Refreshing happens explicitly in AuthService; background refresh
        # timers are unsafe in short-lived Streamlit script runs.
        auto_refresh_token=False,
        persist_session=True,
    )
    return create_client(config.supabase_url, config.supabase_anon_key, options=options)
