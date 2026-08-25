"""Authentication storage scoped to an individual Streamlit browser session.

Supabase sessions must never be stored in a shared server-side file because
that would allow one browser to inherit another browser's authenticated state.
"""

try:  # supabase-py >= 2.11 (supabase_auth package)
    from supabase_auth._sync.storage import SyncSupportedStorage as _SyncStorageBase
except ImportError:  # older supabase-py / standalone gotrue
    from gotrue import SyncStorage as _SyncStorageBase


class SessionAuthStorage(_SyncStorageBase):
    """Supabase storage scoped to one Streamlit browser session.

    ``state`` deliberately has only the mapping protocol as a dependency so
    this auth module remains independent of Streamlit and is straightforward
    to test. Values are namespaced to avoid colliding with UI state.
    """

    _PREFIX = "_auth_storage:"

    def __init__(self, state):
        self._state = state

    def _key(self, key: str) -> str:
        return f"{self._PREFIX}{key}"

    def get_item(self, key: str) -> str | None:
        return self._state.get(self._key(key))

    def set_item(self, key: str, value: str) -> None:
        self._state[self._key(key)] = value

    def remove_item(self, key: str) -> None:
        self._state.pop(self._key(key), None)
