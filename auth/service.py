"""Authentication business layer.

Primary entry point for the application. All provider interaction lives
here; `app.py` calls this service instead of touching Supabase directly.

Responsibilities:
    - request_magic_link(): validate input, throttle, ask provider to email a link
    - resolve_callback(): verify a server-readable magic-link token hash
    - get_current_user(): resolve/validate/refresh the current authenticated user
    - logout(): end the session

Guarantees:
    - No token/code values are ever logged or embedded in error messages.
    - Responses never reveal whether an account exists.
    - This module knows nothing about Zep, agents, LLMs, or chat.
"""

import logging
import re
import time

import httpx
from supabase import Client

try:  # supabase-py >= 2.11 (bundled supabase_auth)
    from supabase_auth.errors import AuthApiError
    from supabase_auth.errors import AuthError as ProviderAuthError
except ImportError:  # older supabase-py / standalone gotrue
    from gotrue.errors import AuthApiError
    from gotrue.errors import AuthError as ProviderAuthError

from auth.client import get_supabase_client
from auth.config import AuthConfig, validate_email
from auth.errors import (
    AuthCallbackError,
    AuthConfigurationError,
    AuthRequestError,
)
from auth.models import AuthenticatedUser
from auth.session import SessionAuthStorage

logger = logging.getLogger("auth.service")

_COOLDOWN_KEY_TEMPLATE = "otp-last-request:{email}"


class AuthService:
    def __init__(
        self,
        config: AuthConfig,
        client_factory: "callable[[], Client] | None" = None,
        clock: "callable[[], float] | None" = None,
        storage=None,
    ):
        self._config = config
        self._storage = storage or SessionAuthStorage({})
        self._client_factory = client_factory or (
            lambda: get_supabase_client(config, self._storage)
        )
        self._client = self._client_factory()
        self._clock = clock or time.time

    # ------------------------------------------------------------------
    # Magic-link request
    # ------------------------------------------------------------------

    def request_magic_link(self, email: str) -> str:
        """Ask the provider to email a magic link. Returns the normalized email.

        Raises AuthRequestError for invalid input, throttling, or provider
        failure. Never reveals whether the address has an account.
        """
        try:
            normalized = validate_email(email)
        except ValueError as exc:
            logger.info("Rejected magic-link request: %s", exc)
            raise AuthRequestError(
                "Please enter a valid email address."
            ) from exc

        self._enforce_cooldown(normalized)

        try:
            self._client.auth.sign_in_with_otp(
                {
                    "email": normalized,
                    "options": {
                        "email_redirect_to": self._config.redirect_url,
                        "should_create_user": self._config.allow_signup,
                    },
                }
            )
        except AuthConfigurationError:
            raise
        except AuthApiError as exc:
            status = getattr(exc, "status", None)
            if status == 429:
                # Provider-side per-email throttle (its own window, which may
                # differ from our local cooldown). Surface the wait time.
                wait = self._provider_wait_seconds(exc)
                logger.warning(
                    "Provider rate-limited magic-link request (~%ss)", wait
                )
                raise AuthRequestError(
                    f"Please wait about {wait}s before requesting another link."
                ) from exc
            if status == 500 and "email" in str(exc).lower():
                # Provider accepted the request but its mail transport failed -
                # almost always a Supabase custom-SMTP (Resend) misconfiguration.
                logger.warning(
                    "Provider failed to deliver auth email (%s). Check Supabase "
                    "custom SMTP settings: verified sender/domain, SMTP key, "
                    "host/port.",
                    type(exc).__name__,
                )
                raise AuthRequestError(
                    "The sign-in link couldn't be delivered right now. "
                    "Please try again shortly."
                ) from exc
            logger.warning(
                "Magic-link request failed (%s)", type(exc).__name__, exc_info=True
            )
            raise AuthRequestError(
                "We couldn't send a sign-in link right now. Please try again later."
            ) from exc
        except (httpx.HTTPError, OSError) as exc:
            logger.warning(
                "Auth provider unreachable: %s", type(exc).__name__, exc_info=True
            )
            raise AuthRequestError(
                "The authentication service is temporarily unavailable."
            ) from exc

        self._mark_requested(normalized)
        return normalized

    def _enforce_cooldown(self, email: str) -> None:
        storage = getattr(self._client.auth, "_storage", None)
        if storage is None or not self._config.otp_cooldown_seconds:
            return
        key = _COOLDOWN_KEY_TEMPLATE.format(
            email=email
        )
        raw = storage.get_item(key)
        now = self._clock()
        if raw:
            try:
                last = float(raw)
            except (TypeError, ValueError):
                return
            elapsed = now - last
            if elapsed < self._config.otp_cooldown_seconds:
                remaining = int(self._config.otp_cooldown_seconds - elapsed) + 1
                logger.info(
                    "Throttled magic-link request for %s", self._mask(email)
                )
                raise AuthRequestError(
                    f"Please wait about {remaining}s before requesting another link."
                )

    def _mark_requested(self, email: str) -> None:
        storage = getattr(self._client.auth, "_storage", None)
        if storage is None:
            return
        key = _COOLDOWN_KEY_TEMPLATE.format(
            email=email
        )
        storage.set_item(key, str(self._clock()))

    @staticmethod
    def _mask(email: str) -> str:
        local, _, domain = email.partition("@")
        prefix = local[:1] if local else "*"
        return f"{prefix}***@{domain}"

    @staticmethod
    def _provider_wait_seconds(exc: Exception) -> int:
        """Extract the provider's countdown ('...after 12 seconds.'); safe int only."""
        match = re.search(r"after\s+(\d+)\s*seconds", str(exc), re.IGNORECASE)
        return int(match.group(1)) + 1 if match else 60

    # ------------------------------------------------------------------
    # Callback handling
    # ------------------------------------------------------------------

    _TOKEN_HASH_TYPE = "email"

    def resolve_callback(self, params) -> AuthenticatedUser:
        """Convert ANY Supabase callback redirect into an authenticated user.

        Accepts only the configured magic-link shape:
            ?token_hash=...&type=email

        `params` is a flat string mapping (e.g. dict(st.query_params)).
        Single purpose only: must not initialize Zep, agents, LLMs, or chat.
        """
        mapping = {str(k): v for k, v in dict(params).items()}
        logger.info("Auth callback received; param keys: %s", sorted(mapping))

        if self._first(mapping.get("error")):
            # Query values are untrusted and may contain sensitive material.
            logger.warning("Provider rejected authentication callback")
            raise AuthCallbackError(
                "The sign-in link was rejected. It may have expired or already "
                "been used - please request a new one."
            )

        token_hash = self._first(mapping.get("token_hash"))
        if token_hash:
            return self._verify_token_hash(token_hash, mapping)

        raise AuthCallbackError(
            "This sign-in link did not contain any authentication data. "
            "Please request a new sign-in link and use it in this browser."
        )

    def _verify_token_hash(self, token_hash: str, mapping) -> AuthenticatedUser:
        """Consume implicit-style links (?token_hash=...&type=...)."""
        otp_type = self._first(mapping.get("type"))
        if otp_type != self._TOKEN_HASH_TYPE:
            logger.warning("Unsupported token-hash callback type")
            raise AuthCallbackError(
                "This sign-in link type is not supported. "
                "Please request a new sign-in link."
            )

        try:
            response = self._client.auth.verify_otp(
                {"token_hash": token_hash, "type": otp_type}
            )
        except AuthConfigurationError:
            raise
        except AuthApiError as exc:
            logger.warning(
                "Token-hash verification rejected (%s)",
                type(exc).__name__,
                exc_info=True,
            )
            raise AuthCallbackError(
                "This sign-in link is invalid, already used, or has expired. "
                "Please request a new one."
            ) from exc
        except (httpx.HTTPError, OSError) as exc:
            logger.warning(
                "Auth provider unreachable during verification: %s",
                type(exc).__name__,
                exc_info=True,
            )
            raise AuthCallbackError(
                "The authentication service is temporarily unavailable. "
                "Please try again."
            ) from exc

        user = self._user_from_response(response)
        if user is None:
            logger.error("Verification returned no usable user object.")
            raise AuthCallbackError(
                "Sign-in could not be completed. Please try again."
            )
        logger.info("Successful authentication for %s", self._mask(user.email))
        return user

    @staticmethod
    def _first(value) -> str | None:
        if isinstance(value, (list, tuple)):
            value = value[0] if value else None
        if value is None:
            return None
        text = str(value).strip()
        return text or None

    # ------------------------------------------------------------------
    # Current-user resolution / session lifecycle
    # ------------------------------------------------------------------

    def get_current_user(self) -> AuthenticatedUser | None:
        """Resolve the current authenticated user, refreshing once if needed."""
        client_auth = self._client.auth

        try:
            response = client_auth.get_user()
        except AuthApiError:
            # Session/token rejected server-side: try one explicit refresh.
            refreshed = self._try_refresh()
            if refreshed is None:
                return None
            response = refreshed
        except (httpx.HTTPError, OSError) as exc:
            logger.warning(
                "Auth provider unreachable while restoring session: %s",
                type(exc).__name__,
                exc_info=True,
            )
            return None

        return self._user_from_response(response)

    def _try_refresh(self):
        try:
            return self._client.auth.refresh_session()
        except (AuthApiError, ProviderAuthError, httpx.HTTPError) as exc:
            logger.info("Session refresh failed (%s)", type(exc).__name__)
            return None
        except OSError as exc:
            logger.warning(
                "Auth provider unreachable during refresh: %s",
                type(exc).__name__,
                exc_info=True,
            )
            return None

    def logout(self) -> None:
        """End the session locally and at the provider (best effort)."""
        try:
            self._client.auth.sign_out()
        except (AuthApiError, ProviderAuthError, httpx.HTTPError, OSError) as exc:
            logger.warning(
                "Provider sign-out issue (%s); clearing local state anyway.",
                type(exc).__name__,
            )
        self._clear_local_auth_state()

    def _clear_local_auth_state(self) -> None:
        # sign_out() owns the provider-specific key names. Do not guess or
        # retain token storage keys here; they vary across SDK versions.
        return None

    # ----------------------------------------------------------------------------------------

    def _user_from_response(self, response) -> AuthenticatedUser | None:
        user = getattr(response, "user", None)
        if user is None:
            return None
        user_id = getattr(user, "id", None)
        if not user_id:
            return None
        email = getattr(user, "email", None) or ""
        return AuthenticatedUser(id=str(user_id), email=str(email))
