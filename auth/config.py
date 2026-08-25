"""Centralized authentication configuration.

Configuration is read once, from the application's existing mechanism
(environment variables populated via `.env`, optionally merged from
`.streamlit/secrets.toml` by the app bootstrap). No module reads
`st.secrets` directly here so this layer stays UI-free.
"""

import os
from dataclasses import dataclass

from auth.errors import AuthConfigurationError

_TRUTHY = {"1", "true", "yes", "on"}
_DEFAULT_REDIRECT_URL = "http://localhost:8501"
_MAX_EMAIL_LEN = 254


@dataclass(frozen=True)
class AuthConfig:
    supabase_url: str
    supabase_anon_key: str
    redirect_url: str
    allow_signup: bool = True
    otp_cooldown_seconds: float = 60.0


def load_auth_config(environ: dict | None = None) -> AuthConfig:
    env = os.environ if environ is None else environ

    def _get(name: str) -> str | None:
        value = env.get(name)
        return value.strip() if isinstance(value, str) else value

    supabase_url = _get("SUPABASE_URL")
    supabase_anon_key = _get("SUPABASE_ANON_KEY")

    missing = [
        name
        for name, value in (
            ("SUPABASE_URL", supabase_url),
            ("SUPABASE_ANON_KEY", supabase_anon_key),
        )
        if not value
    ]
    if missing:
        raise AuthConfigurationError(
            "Missing required authentication configuration: " + ", ".join(missing)
        )

    if not supabase_url.startswith(("http://", "https://")):
        raise AuthConfigurationError("SUPABASE_URL must be a valid http(s) URL.")

    redirect_url = _get("AUTH_REDIRECT_URL") or _DEFAULT_REDIRECT_URL
    allow_signup_raw = _get("AUTH_ALLOW_SIGNUP")
    allow_signup = allow_signup_raw is None or allow_signup_raw.lower() in _TRUTHY

    cooldown_raw = _get("AUTH_OTP_COOLDOWN_SECONDS")
    try:
        cooldown = float(cooldown_raw) if cooldown_raw else 60.0
    except ValueError as exc:
        raise AuthConfigurationError(
            "AUTH_OTP_COOLDOWN_SECONDS must be a number."
        ) from exc

    return AuthConfig(
        supabase_url=supabase_url,
        supabase_anon_key=supabase_anon_key or "",
        redirect_url=redirect_url,
        allow_signup=allow_signup,
        otp_cooldown_seconds=max(cooldown, 0.0),
    )


def validate_email(email: object) -> str:
    """Basic normalization/validation; the provider owns real semantics."""
    if email is None:
        raise ValueError("Email is required.")
    normalized = str(email).strip().lower()
    if not normalized:
        raise ValueError("Email must not be empty.")
    if len(normalized) > _MAX_EMAIL_LEN:
        raise ValueError("Email is too long.")
    local, sep, domain = normalized.partition("@")
    if (
        sep != "@"
        or not local
        or not domain
        or "." not in domain
        or domain.startswith(".")
        or domain.endswith(".")
        or any(ch.isspace() for ch in normalized)
    ):
        raise ValueError("Email address is not valid.")
    return normalized
