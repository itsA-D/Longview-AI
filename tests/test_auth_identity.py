"""Identity mapping tests: stable, unique, provider-derived user identity."""

import pytest

from auth.config import validate_email
from auth.errors import AuthRequestError
from auth.models import AuthenticatedUser
from memory.identity import get_app_user_id


def _user(uid, email):
    return AuthenticatedUser(id=uid, email=email)


class TestAppUserId:
    def test_same_authenticated_user_maps_to_same_app_id(self):
        # Same provider id regardless of any other attribute
        assert get_app_user_id(_user("uuid-1", "a@x.com")) == get_app_user_id(
            _user("uuid-1", "totally-different@y.org")
        )

    def test_different_users_get_different_ids(self):
        assert get_app_user_id(_user("uuid-1", "a@x.com")) != get_app_user_id(
            _user("uuid-2", "a@x.com")
        )

    def test_identity_is_namespaced_and_not_name_derived(self):
        app_id = get_app_user_id(_user("8f6e0a2d", "john.smith@example.com"))
        assert app_id == "supabase:8f6e0a2d"
        assert "john" not in app_id and "smith" not in app_id

    def test_empty_provider_id_rejected(self):
        with pytest.raises(ValueError):
            get_app_user_id(_user("", "a@x.com"))


class TestMaskedEmail:
    @pytest.mark.parametrize(
        ("email", "expected"),
        [
            ("jane@example.com", "j***@example.com"),
            ("jane.doe+tag@example.co.uk", "j***@example.co.uk"),
            ("x@test.io", "x***@test.io"),
            ("@nodomain.com", "****@nodomain.com"),
        ],
    )
    def test_masking(self, email, expected):
        assert _user("u", email).masked_email == expected


class TestEmailValidation:
    def test_normalization(self):
        assert validate_email("  Jane.Doe@EXAMPLE.COM \n") == "jane.doe@example.com"

    @pytest.mark.parametrize(
        "bad",
        [
            "",
            "   ",
            None,
            "no-at-sign",
            "a@b",
            "@example.com",
            "user@",
            "user@.com",
            "user@domain.",
            "two words@example.com",
            "a" * 250 + "@toolong.com",
        ],
    )
    def test_rejections(self, bad):
        with pytest.raises(ValueError):
            validate_email(bad)


class TestEnumerationProtection:
    def test_invalid_input_error_does_not_mention_accounts(self, fake_client, auth_config):
        from auth.service import AuthService

        service = AuthService(auth_config, client_factory=lambda: fake_client)
        with pytest.raises(AuthRequestError) as excinfo:
            service.request_magic_link("not-an-email")
        message = str(excinfo.value).lower()
        assert "exist" not in message
        assert "account" not in message
