"""AuthService unit tests: request, callback, session lifecycle, safety.

All provider interaction goes through the FakeClient from conftest.py,
so no network is involved.
"""

import httpx
import pytest

from auth.errors import AuthCallbackError, AuthRequestError
from auth.service import AuthService
from conftest import API_ERROR_FACTORY as AuthApiError, FakeClient


class RefreshedUser:
    id = "refreshed-uuid"
    email = "refreshed@example.com"

API_ERROR = AuthApiError("provider said no", 400, None)


@pytest.fixture
def service(fake_client, auth_config):
    return AuthService(auth_config, client_factory=lambda: fake_client)


def _last_call(fake_client, name):
    calls = [c for c in fake_client.auth.calls if c[0] == name]
    assert calls, f"expected a {name} call"
    return calls[-1][1]


class TestRequestMagicLink:
    def test_happy_path_sends_magic_link_request(self, service, fake_client, auth_config):
        result = service.request_magic_link("  Jane@Example.COM ")
        assert result == "jane@example.com"

        kwargs = _last_call(fake_client, "sign_in_with_otp")["credentials"]
        assert kwargs["email"] == "jane@example.com"
        options = kwargs["options"]
        assert options["email_redirect_to"] == auth_config.redirect_url
        assert options["should_create_user"] == auth_config.allow_signup

    @pytest.mark.parametrize("bad", ["", "   ", None, "not-an-email", "a@b"])
    def test_invalid_input_rejected_before_provider_call(
        self, fake_client, auth_config, bad
    ):
        service = AuthService(auth_config, client_factory=lambda: fake_client)
        with pytest.raises(AuthRequestError):
            service.request_magic_link(bad)
        assert not [c for c in fake_client.auth.calls if c[0] == "sign_in_with_otp"]

    def test_respect_signup_policy(self, fake_client, auth_config):
        from dataclasses import replace

        closed = replace(auth_config, allow_signup=False)
        service = AuthService(closed, client_factory=lambda: fake_client)
        service.request_magic_link("new-user@example.com")
        kwargs = _last_call(fake_client, "sign_in_with_otp")["credentials"]
        assert kwargs["options"]["should_create_user"] is False

    def test_cooldown_blocks_immediate_repeat(self, fake_client, auth_config):
        clock = {"now": 1000.0}
        service = AuthService(
            auth_config, client_factory=lambda: fake_client, clock=lambda: clock["now"]
        )
        service.request_magic_link("user@example.com")
        with pytest.raises(AuthRequestError, match="wait"):
            service.request_magic_link("user@example.com")
        # different email is not throttled by the first one
        service.request_magic_link("other@example.com")

    def test_cooldown_expires(self, fake_client, auth_config):
        clock = {"now": 1000.0}
        service = AuthService(
            auth_config, client_factory=lambda: fake_client, clock=lambda: clock["now"]
        )
        service.request_magic_link("user@example.com")
        clock["now"] += auth_config.otp_cooldown_seconds + 1
        service.request_magic_link("user@example.com")
        otp_calls = [c for c in fake_client.auth.calls if c[0] == "sign_in_with_otp"]
        assert len(otp_calls) == 2

    def test_provider_error_maps_to_safe_request_error(self, fake_client, auth_config):
        fake_client.auth.otp_error = API_ERROR
        service = AuthService(auth_config, client_factory=lambda: fake_client)
        with pytest.raises(AuthRequestError) as excinfo:
            service.request_magic_link("user@example.com")
        assert "provider said no" not in str(excinfo.value)

    def test_provider_rate_limit_surfaces_wait_countdown(self, fake_client, auth_config):
        fake_client.auth.otp_error = AuthApiError(
            "For security purposes, you can only request this after 12 seconds.",
            429,
            None,
        )
        service = AuthService(auth_config, client_factory=lambda: fake_client)
        with pytest.raises(AuthRequestError, match=r"wait about 13s"):
            service.request_magic_link("user@example.com")

    def test_provider_rate_limit_without_parseable_wait_uses_default(
        self, fake_client, auth_config
    ):
        fake_client.auth.otp_error = AuthApiError("slow down", 429, None)
        service = AuthService(auth_config, client_factory=lambda: fake_client)
        with pytest.raises(AuthRequestError, match=r"wait about 60s"):
            service.request_magic_link("user@example.com")

    def test_email_delivery_failure_is_distinct(self, fake_client, auth_config):
        fake_client.auth.otp_error = AuthApiError(
            "Error sending magic link email", 500, None
        )
        service = AuthService(auth_config, client_factory=lambda: fake_client)
        with pytest.raises(AuthRequestError, match="couldn't be delivered"):
            service.request_magic_link("user@example.com")

    def test_generic_500_keeps_safe_message(self, fake_client, auth_config):
        fake_client.auth.otp_error = AuthApiError("boom", 500, None)
        service = AuthService(auth_config, client_factory=lambda: fake_client)
        with pytest.raises(AuthRequestError, match="try again later"):
            service.request_magic_link("user@example.com")

    def test_network_failure_maps_to_unavailable(self, fake_client, auth_config):
        fake_client.auth.otp_error = httpx.ConnectError("boom")
        service = AuthService(auth_config, client_factory=lambda: fake_client)
        with pytest.raises(AuthRequestError, match="temporarily unavailable"):
            service.request_magic_link("user@example.com")


class TestGetCurrentUser:
    def test_valid_session_resolves_user(self, service):
        assert service.get_current_user().email == "jane@example.com"

    def test_expired_session_with_failed_refresh_is_none(self, fake_client, auth_config):
        fake_client.auth.get_user_error = AuthApiError("expired", 401, None)
        fake_client.auth.refresh_error = AuthApiError("no refresh", 400, None)
        service = AuthService(auth_config, client_factory=lambda: fake_client)
        assert service.get_current_user() is None

    def test_expired_session_recovers_via_refresh(self, fake_client, auth_config):
        fake_client.auth.get_user_error = AuthApiError("expired", 401, None)
        fake_client.auth.refreshed_user = RefreshedUser()
        service = AuthService(auth_config, client_factory=lambda: fake_client)
        user = service.get_current_user()
        assert user is not None and user.id == "refreshed-uuid"

    def test_provider_down_during_restore_is_none(self, fake_client, auth_config):
        fake_client.auth.get_user_error = httpx.ConnectError("down")
        fake_client.auth.refresh_error = httpx.ConnectError("down")
        service = AuthService(auth_config, client_factory=lambda: fake_client)
        assert service.get_current_user() is None


class TestResolveCallback:
    """Only server-readable token-hash callbacks are accepted."""

    @pytest.mark.parametrize("otp_type", ["email"])
    def test_token_hash_link_verified(self, service, fake_client, otp_type):
        user = service.resolve_callback(
            {"token_hash": "abc123", "type": otp_type}
        )
        assert user.email == "jane@example.com"
        params = _last_call(fake_client, "verify_otp")["params"]
        assert params == {"token_hash": "abc123", "type": otp_type}

    def test_missing_token_hash_type_is_rejected(self, service, fake_client):
        with pytest.raises(AuthCallbackError, match="not supported"):
            service.resolve_callback({"token_hash": "abc123"})
        assert not fake_client.auth.calls

    @pytest.mark.parametrize("bad_type", ["sms", "phone_change", "DROP TABLE"])
    def test_unsupported_token_hash_types_rejected(
        self, fake_client, auth_config, bad_type
    ):
        service = AuthService(auth_config, client_factory=lambda: fake_client)
        with pytest.raises(AuthCallbackError, match="not supported"):
            service.resolve_callback({"token_hash": "x", "type": bad_type})
        assert not [c for c in fake_client.auth.calls if c[0] == "verify_otp"]

    def test_provider_error_param_fails_safely(self, fake_client, auth_config):
        service = AuthService(auth_config, client_factory=lambda: fake_client)
        with pytest.raises(AuthCallbackError, match="rejected"):
            service.resolve_callback(
                {
                    "error": "access_denied",
                    "error_description": "email link is invalid",
                }
            )
        # provider never contacted
        assert not fake_client.auth.calls

    def test_expired_token_hash_fails_safely(self, fake_client, auth_config):
        fake_client.auth.verify_error = API_ERROR
        service = AuthService(auth_config, client_factory=lambda: fake_client)
        with pytest.raises(AuthCallbackError, match="already used, or has expired"):
            service.resolve_callback({"token_hash": "old", "type": "email"})

    def test_no_payload_raises_actionable_error(self, fake_client, auth_config):
        service = AuthService(auth_config, client_factory=lambda: fake_client)
        with pytest.raises(AuthCallbackError, match="did not contain"):
            service.resolve_callback({"foo": "bar"})
        assert not fake_client.auth.calls

    def test_network_failure_during_verification(self, fake_client, auth_config):
        fake_client.auth.verify_error = httpx.ConnectError("down")
        service = AuthService(auth_config, client_factory=lambda: fake_client)
        with pytest.raises(AuthCallbackError, match="temporarily unavailable"):
            service.resolve_callback({"token_hash": "x", "type": "email"})

    def test_token_hash_value_is_trimmed(self, service, fake_client):
        service.resolve_callback({"token_hash": ["  padded-token  "], "type": "email"})
        params = _last_call(fake_client, "verify_otp")["params"]
        assert params["token_hash"] == "padded-token"


class TestLogout:
    def test_logout_delegates_token_cleanup_to_provider(self, service, fake_client):
        service.logout()

        _last_call(fake_client, "sign_out")

    def test_logout_survives_provider_errors(self, fake_client, auth_config):
        fake_client.auth.sign_out_error = httpx.ConnectError("down")
        service = AuthService(auth_config, client_factory=lambda: fake_client)
        service.logout()  # must not raise; local state still cleared
