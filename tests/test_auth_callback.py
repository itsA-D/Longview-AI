"""Token-hash callback resolution tests (spec §12/§32).

Focused on the callback entry point the app calls BEFORE any login UI:
    - no callback params
    - valid token_hash + type=email
    - invalid type / invalid token / expired token / provider failure
    - query cleanup is performed by the caller (contract documented)
    - SECURITY: tokens never appear in logs (spec §12 "Never log")
"""

import logging

import httpx
import pytest

from conftest import API_ERROR_FACTORY as AuthApiError, FakeClient

from auth.errors import AuthCallbackError
from auth.service import AuthService

API_ERROR = AuthApiError("provider said no", 400, None)


@pytest.fixture
def service(fake_client, auth_config):
    return AuthService(auth_config, client_factory=lambda: fake_client)


class TestNoCallbackParams:
    def test_missing_token_hash_is_rejected(self, service, fake_client):
        with pytest.raises(AuthCallbackError):
            service.resolve_callback({"type": "email"})
        assert not fake_client.auth.calls

    def test_empty_params_are_rejected(self, service, fake_client):
        with pytest.raises(AuthCallbackError):
            service.resolve_callback({})
        assert not fake_client.auth.calls


class TestValidTokenHash:
    def test_type_email_verifies_via_provider(self, service, fake_client):
        user = service.resolve_callback(
            {"token_hash": "tok-123", "type": "email"}
        )
        assert user.email == "jane@example.com"
        assert fake_client.auth.calls[-1] == (
            "verify_otp",
            {"params": {"token_hash": "tok-123", "type": "email"}},
        )

    def test_missing_type_is_rejected(self, service, fake_client):
        with pytest.raises(AuthCallbackError, match="not supported"):
            service.resolve_callback({"token_hash": "tok-123"})
        assert not fake_client.auth.calls


class TestInvalidCallbacks:
    @pytest.mark.parametrize("bad_type", ["sms", "phone_change", "recovery2"])
    def test_unsupported_type_fails_without_provider_call(
        self, service, fake_client, bad_type
    ):
        with pytest.raises(AuthCallbackError, match="not supported"):
            service.resolve_callback({"token_hash": "t", "type": bad_type})
        verify_calls = [c for c in fake_client.auth.calls if c[0] == "verify_otp"]
        assert not verify_calls

    def test_rejected_token_maps_to_safe_message(self, fake_client, auth_config):
        fake_client.auth.verify_error = API_ERROR
        service = AuthService(auth_config, client_factory=lambda: fake_client)
        with pytest.raises(AuthCallbackError, match="invalid, already used"):
            service.resolve_callback({"token_hash": "used", "type": "email"})

    def test_provider_outage_maps_to_safe_message(self, fake_client, auth_config):
        fake_client.auth.verify_error = httpx.ConnectError("down")
        service = AuthService(auth_config, client_factory=lambda: fake_client)
        with pytest.raises(AuthCallbackError, match="temporarily unavailable"):
            service.resolve_callback({"token_hash": "t", "type": "email"})

    def test_error_param_short_circuits(self, service, fake_client):
        with pytest.raises(AuthCallbackError, match="rejected"):
            service.resolve_callback({"error": "access_denied"})
        assert not fake_client.auth.calls


class TestQueryCleanupContract:
    """app.handle_auth_callback clears st.query_params after resolution.

    The service contract here: resolution must be one-shot; nothing it
    returns or stores keeps the raw params alive for later runs.
    """

    def test_service_does_not_persist_raw_params(self, service, fake_storage):
        service.resolve_callback({"token_hash": "tok-123", "type": "email"})
        # Only cooldown markers may live in storage - never callback payloads.
        for key in fake_storage.data:
            assert "tok-123" not in str(fake_storage.data[key])


class TestTokenLoggingProhibition:
    """Spec §12: token_hash / access_token / refresh_token / code are NEVER
    logged - at any level, success or failure."""

    SECRET_VALUES = ("tok-super-secret", "code-super-secret")

    def _assert_no_secrets_logged(self, caplog):
        emitted = "\n".join(
            f"{rec.levelname}:{rec.getMessage()}" for rec in caplog.records
        )
        for secret in self.SECRET_VALUES:
            assert secret not in emitted, f"secret leaked into logs: {secret}"

    def test_success_path_never_logs_tokens(self, service, caplog):
        with caplog.at_level(logging.DEBUG, logger="auth"):
            service.resolve_callback({"token_hash": "tok-super-secret", "type": "email"})
        self._assert_no_secrets_logged(caplog)

    def test_callback_with_an_unexpected_code_never_logs_it(self, service, caplog):
        with caplog.at_level(logging.DEBUG, logger="auth"):
            with pytest.raises(AuthCallbackError):
                service.resolve_callback({"code": "code-super-secret"})
        self._assert_no_secrets_logged(caplog)

    def test_failure_path_never_logs_tokens(self, fake_client, auth_config, caplog):
        fake_client.auth.verify_error = API_ERROR
        service = AuthService(auth_config, client_factory=lambda: fake_client)
        with caplog.at_level(logging.DEBUG, logger="auth"):
            with pytest.raises(AuthCallbackError):
                service.resolve_callback({"token_hash": "tok-super-secret", "type": "email"})
        self._assert_no_secrets_logged(caplog)

    def test_unexpected_code_is_never_logged(self, fake_client, auth_config, caplog):
        service = AuthService(auth_config, client_factory=lambda: fake_client)
        with caplog.at_level(logging.DEBUG, logger="auth"):
            with pytest.raises(AuthCallbackError):
                service.resolve_callback({"code": "code-super-secret"})
        self._assert_no_secrets_logged(caplog)

    def test_param_keys_logged_but_not_values(self, service, caplog):
        with caplog.at_level(logging.INFO, logger="auth"):
            service.resolve_callback(
                {"token_hash": "tok-super-secret", "type": "email"}
            )
        keys_line = next(
            (r.getMessage() for r in caplog.records if "param keys" in r.getMessage()),
            "",
        )
        assert "token_hash" in keys_line  # safe metadata only
        self._assert_no_secrets_logged(caplog)
