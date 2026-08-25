"""Passwordless email magic-link authentication (Supabase token-hash flow)."""

from auth.config import AuthConfig, load_auth_config
from auth.errors import (
    AuthCallbackError,
    AuthConfigurationError,
    AuthError,
    AuthRequestError,
    AuthSessionError,
)
from auth.models import AuthenticatedUser
from auth.service import AuthService
from auth.session import SessionAuthStorage

__all__ = [
    "AuthConfig",
    "load_auth_config",
    "AuthError",
    "AuthConfigurationError",
    "AuthRequestError",
    "AuthSessionError",
    "AuthCallbackError",
    "AuthenticatedUser",
    "AuthService",
    "SessionAuthStorage",
]
