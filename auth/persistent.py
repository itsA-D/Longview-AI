"""Per-browser persistent authentication storage (refresh-safe sessions).

Problem solved
--------------
Streamlit wipes ``st.session_state`` whenever the browser reloads the page,
which previously destroyed the Supabase session and forced users through the
magic-link flow again after every refresh.

Design
------
- Within one Streamlit session the storage behaves exactly like
  ``SessionAuthStorage``: in-memory, namespaced, isolated.
- Every write is additionally mirrored to a per-device JSON file under
  ``.auth_devices/``. The file is keyed by an unguessable random device
  identifier that the browser carries in a cookie (``zepma_device``), so only
  the browser that performed the login can restore its own session.
  Browsers without the cookie see nothing - this preserves the isolation
  guarantee that disqualified a single shared server-side token file.

This module is deliberately UI-free: it never reads cookies or renders
JavaScript itself. The application layer resolves the cookie value, passes it
in here, and owns cookie writing/clearing.
"""

import json
import os
import re
import secrets
import tempfile
import time
from pathlib import Path

try:  # supabase-py >= 2.11 (supabase_auth package)
    from supabase_auth._sync.storage import SyncSupportedStorage as _SyncStorageBase
except ImportError:  # older supabase-py / standalone gotrue
    from gotrue import SyncStorage as _SyncStorageBase

COOKIE_NAME = "zepma_device"
DEFAULT_DEVICE_DIR = ".auth_devices"
DEVICE_TTL_SECONDS = 30 * 24 * 60 * 60  # stale device files purged after 30 days

# Unguessable ids only; also blocks path traversal via the filename.
_DEVICE_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{32,86}$")


def new_device_id() -> str:
    """256-bit random identifier for a browser device."""
    return secrets.token_urlsafe(32)


def valid_device_id(device_id: object) -> bool:
    return bool(isinstance(device_id, str) and _DEVICE_ID_PATTERN.match(device_id))


class DeviceAuthStorage(_SyncStorageBase):
    """Supabase token storage that survives Streamlit session resets.

    ``state`` is the live mapping (usually ``st.session_state``) used as the
    fast in-process cache. When ``device_id`` is provided, all auth keys -
    plus any UI keys listed in ``extra_keys`` the app wants to survive a
    reload - are mirrored to ``<device_dir>/<device_id>.json`` on every write
    and re-seeded from it on construction.
    """

    _PREFIX = "_auth_storage:"

    def __init__(self, state, device_id=None, device_dir=DEFAULT_DEVICE_DIR,
                 extra_keys=()):
        self._state = state
        self._dir = Path(device_dir)
        self._extra_keys = tuple(extra_keys)
        self.device_id = device_id if valid_device_id(device_id) else None
        self._restored = False
        self._restore()

    # -- application API ---------------------------------------------------

    def ensure_device(self) -> str:
        """Assign a fresh device id if none exists, flushing buffered state.

        Called once, right after the first successful authentication, so the
        just-established session is persisted and the caller can hand the id
        to the browser as a cookie.
        """
        if self.device_id is None:
            self.device_id = new_device_id()
            self._save()
        return self.device_id

    def wipe_device(self) -> None:
        """Remove persisted device data (logout / identity change)."""
        if self.device_id:
            try:
                self._path(self.device_id).unlink(missing_ok=True)
            except OSError:
                pass
        for key in list(self._state.keys()):
            if isinstance(key, str) and (
                key.startswith(self._PREFIX) or key in self._extra_keys
            ):
                self._state.pop(key, None)
        self.device_id = None
        self._restored = False

    # -- supabase storage protocol ------------------------------------------

    def _key(self, key: str) -> str:
        return f"{self._PREFIX}{key}"

    def get_item(self, key: str):
        return self._state.get(self._key(key))

    def set_item(self, key: str, value: str) -> None:
        self._state[self._key(key)] = value
        self._save()

    def remove_item(self, key: str) -> None:
        self._state.pop(self._key(key), None)
        self._save()

    # -- persistence internals ------------------------------------------------

    def _path(self, device_id: str) -> Path:
        return self._dir / f"{device_id}.json"

    def _restore(self) -> None:
        if self.device_id is None or self._restored:
            return
        data = _load_json(self._path(self.device_id))
        for key, value in data.items():
            if isinstance(key, str) and (
                key.startswith(self._PREFIX) or key in self._extra_keys
            ):
                self._state[key] = value
        self._restored = True

    def _save(self) -> None:
        """Mirror current state to the device file (no-op before first login).

        Without a device id nothing touches disk: pre-auth state stays purely
        in memory, exactly like SessionAuthStorage.
        """
        if self.device_id is None:
            return
        payload = {
            key: value
            for key, value in self._state.items()
            if isinstance(key, str)
            and (key.startswith(self._PREFIX) or key in self._extra_keys)
        }
        _atomic_write_json(self._path(self.device_id), payload)


def cleanup_stale_devices(
    device_dir: str | Path = DEFAULT_DEVICE_DIR,
    ttl_seconds: int = DEVICE_TTL_SECONDS,
) -> None:
    """Best-effort purge of device files untouched longer than ttl_seconds."""
    directory = Path(device_dir)
    if not directory.is_dir():
        return
    cutoff = time.time() - ttl_seconds
    for path in directory.glob("*.json"):
        try:
            if path.stat().st_mtime < cutoff:
                path.unlink(missing_ok=True)
        except OSError:
            continue


def _load_json(path: Path) -> dict:
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        # Missing or corrupted file simply means "nothing to restore".
        return {}


def _atomic_write_json(path: Path, payload: dict) -> None:
    temp_name = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temp_name = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(payload, handle)
        os.replace(temp_name, path)
    except OSError:
        # Persistence is best-effort; an in-memory session still works.
        if temp_name:
            try:
                os.unlink(temp_name)
            except OSError:
                pass
