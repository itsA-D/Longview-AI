"""Internal representation of an authenticated user.

Deliberately minimal: only fields the application actually needs.
Provider-specific user objects never leave the auth layer.
"""

from dataclasses import dataclass


def mask_email(email: str) -> str:
    """Minimally identifying form: j***@example.com (§33 of the auth plan)."""
    local, _, domain = email.partition("@")
    if not domain:
        return "***"
    prefix = local[0] if local else "*"
    return f"{prefix}***@{domain}"


@dataclass(frozen=True)
class AuthenticatedUser:
    id: str
    email: str

    @property
    def masked_email(self) -> str:
        return mask_email(self.email)
