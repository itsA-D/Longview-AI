"""Identity mapping between authentication and memory systems."""

from auth.models import AuthenticatedUser

_IDENTITY_NAMESPACE = "supabase"


def get_app_user_id(user: AuthenticatedUser) -> str:
    """Map an authenticated user to the stable application/memory identity.

    This is the ONLY supported route for generating Zep user identities.
    Identity is derived from the provider-validated user id, never from
    names or client-supplied values.
    """
    if not user.id:
        raise ValueError("Authenticated user has no id.")
    return f"{_IDENTITY_NAMESPACE}:{user.id}"
