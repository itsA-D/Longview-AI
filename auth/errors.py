"""Authentication error hierarchy.

The UI shows safe, generic messages; detailed diagnostics stay in logs.
Raw provider exceptions must never reach the user or carry tokens.
"""


class AuthError(Exception):
    """Base class for all authentication errors."""


class AuthConfigurationError(AuthError):
    """Authentication is not configured correctly (missing/invalid settings)."""


class AuthRequestError(AuthError):
    """A magic-link request failed (invalid input, throttled, provider down)."""


class AuthSessionError(AuthError):
    """An authenticated session could not be established, restored, or ended."""


class AuthCallbackError(AuthError):
    """A callback (authorization code) was invalid, expired, or already used."""
