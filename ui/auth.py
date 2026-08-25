"""Login / check-email / authenticated-header UI.

Intentionally minimal (plan §32-34): authentication UI must not dominate
the application. All logic lives in AuthService; this module only renders.
"""

import streamlit as st

from auth.errors import AuthConfigurationError, AuthRequestError
from auth.models import mask_email

_CHECK_EMAIL_KEY = "auth_check_email"
_EMAIL_INPUT_KEY = "auth_email_input"

_GENERIC_SUCCESS = "If this email is eligible, we'll send a sign-in link."


def _centered_container():
    st.markdown("<br><br>", unsafe_allow_html=True)
    return st.container(border=True)


def render_login(auth_service) -> None:
    """Passwordless entry point. Handles request + check-email states."""
    if st.session_state.get(_CHECK_EMAIL_KEY):
        _render_check_email()
        return

    with _centered_container():
        st.markdown(
            "<h2 style='text-align:center; margin-bottom:0;'>🔐 Sign in</h2>",
            unsafe_allow_html=True,
        )
        st.caption("Enter your email to continue")

        email = st.text_input(
            "Email",
            key=_EMAIL_INPUT_KEY,
            placeholder="you@example.com",
            autocomplete="email",
        )

        if st.button("Send magic link", type="primary", use_container_width=True):
            try:
                normalized = auth_service.request_magic_link(email)
                st.session_state[_CHECK_EMAIL_KEY] = mask_email(normalized)
                st.rerun()
            except AuthRequestError as exc:
                # Message text is pre-designed to be safe (no account hints).
                st.error(str(exc))
            except AuthConfigurationError:
                st.error("Authentication is temporarily unavailable.")

        st.caption("We'll email you a secure sign-in link.")


def _render_check_email() -> None:
    masked = st.session_state.get(_CHECK_EMAIL_KEY, "")
    with _centered_container():
        st.markdown(
            "<h2 style='text-align:center; margin-bottom:0;'>📬 Check your email</h2>",
            unsafe_allow_html=True,
        )
        st.markdown(
            f"<p style='text-align:center;'>We sent a sign-in link to "
            f"<b>{masked}</b></p>",
            unsafe_allow_html=True,
        )
        st.caption("The link is single-use and expires shortly.")
        if st.button("Send again", use_container_width=True):
            del st.session_state[_CHECK_EMAIL_KEY]
            st.rerun()

        with st.expander("Link didn't work?"):
            st.markdown(
                "- Each link is **single-use** - request a new one instead of "
                "re-clicking an old email.\n"
                "- If clicking the link just brings you back to this page (or "
                "shows a blank page), your Supabase email templates are still "
                "hardcoding the destination. In **Authentication → Emails → "
                "Templates**, set BOTH the *Magic Link* and *Confirm Signup* "
                "button URLs to:\n\n"
                "    `{{ .RedirectTo }}?token_hash={{{{ .TokenHash }}}}&type=email`\n\n"
                "  `{{ .RedirectTo }}` uses the redirect URL this app supplies "
                "(`AUTH_REDIRECT_URL`) - never hardcode a host into the "
                "template. See doc/FIX_HISTORY.md, Fix #7."
            )


def render_authenticated_sidebar(user) -> bool:
    """Compact identity block for the sidebar. Returns True on logout click."""
    st.markdown(
        f"<p style='margin-bottom:0; font-size:0.9rem;'>👤 {user.masked_email}</p>",
        unsafe_allow_html=True,
    )
    return st.button("Logout", key="auth_logout", use_container_width=False)
