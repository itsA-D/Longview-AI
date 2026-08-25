"""Shared test fixtures and fakes (no network access required)."""

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

try:
    from supabase_auth.errors import AuthApiError as _AuthApiError
except ImportError:
    from gotrue.errors import AuthApiError as _AuthApiError

from auth.config import AuthConfig

API_ERROR_FACTORY = _AuthApiError


class FakeSyncStorage:
    """In-memory stand-in for supabase_auth SyncSupportedStorage."""

    def __init__(self):
        self.data = {}

    def get_item(self, key):
        return self.data.get(key)

    def set_item(self, key, value):
        self.data[key] = value

    def remove_item(self, key):
        self.data.pop(key, None)


class FakeUser:
    def __init__(self, id="user-uuid-1", email="jane@example.com"):
        self.id = id
        self.email = email


class FakeResponse:
    def __init__(self, user=None):
        self.user = user or FakeUser()


class FakeAuthAPI:
    """Mimics the subset of supabase_auth's sync API used by AuthService."""

    def __init__(self, storage=None):
        self._storage = storage if storage is not None else FakeSyncStorage()
        self.calls = []
        self.otp_error = None
        self.exchange_error = None
        self.verify_error = None
        self.set_session_error = None
        self.get_user_error = None
        self.refresh_error = None
        self.sign_out_error = None
        self.pending_user = FakeUser()
        self.refreshed_user = FakeUser()

    # -- helpers ------------------------------------------------------

    def _record(self, name, **kwargs):
        self.calls.append((name, kwargs))

    def _fail_or(self, error, payload):
        if error is not None:
            raise error
        return payload

    # -- provider surface ----------------------------------------------

    def sign_in_with_otp(self, credentials):
        self._record("sign_in_with_otp", credentials=credentials)
        return self._fail_or(
            self.otp_error, object()
        )

    def exchange_code_for_session(self, params):
        self._record("exchange_code_for_session", params=dict(params))
        return self._fail_or(self.exchange_error, FakeResponse(user=self.pending_user))

    def verify_otp(self, params):
        self._record("verify_otp", params=dict(params))
        return self._fail_or(self.verify_error, FakeResponse(user=self.pending_user))

    def set_session(self, access_token=None, refresh_token=None):
        self._record(
            "set_session",
            access_token=access_token,
            refresh_token=refresh_token,
        )
        return self._fail_or(
            self.set_session_error, FakeResponse(user=self.pending_user)
        )

    def get_user(self, jwt=None):
        self._record("get_user", jwt=jwt)
        return self._fail_or(self.get_user_error, FakeResponse(user=self.pending_user))

    def refresh_session(self, refresh_token=None):
        self._record("refresh_session")
        return self._fail_or(
            self.refresh_error, FakeResponse(user=self.refreshed_user)
        )

    def sign_out(self, options=None):
        self._record("sign_out")
        return self._fail_or(self.sign_out_error, None)


class FakeClient:
    def __init__(self, storage=None):
        self.auth = FakeAuthAPI(storage)


@pytest.fixture
def auth_config(tmp_path):
    return AuthConfig(
        supabase_url="https://test.supabase.co",
        supabase_anon_key="anon-key",
        redirect_url="http://localhost:8501",
        allow_signup=True,
        otp_cooldown_seconds=30,
    )


@pytest.fixture
def fake_storage():
    return FakeSyncStorage()


@pytest.fixture
def fake_client(fake_storage):
    return FakeClient(storage=fake_storage)
