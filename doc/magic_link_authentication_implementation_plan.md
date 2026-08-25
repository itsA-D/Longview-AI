# Magic-Link Authentication & Memory Isolation Implementation Plan

## Project Scope

This document defines the implementation plan for adding **passwordless email magic-link authentication** to the existing Streamlit + Zep memory assistant.

The implementation must:

- Add real user authentication using a magic-link flow.
- Establish a stable authenticated application identity.
- Eliminate the current name-based identity collision problem.
- Fix the current session/thread identity bug without redesigning unrelated functionality.
- Preserve existing agent, LLM, UI, and Zep behavior wherever possible.
- Keep authentication, memory, and conversation identity as separate concerns.
- Add the authentication UI **only after the underlying authentication and identity implementation is complete and tested**.
- Handle security, failure, and edge cases robustly.
- Avoid unnecessary refactoring or breaking changes.

The recommended authentication provider for this implementation is **Supabase Auth**, using passwordless email magic links.

---

# 1. Engineering Principles

The implementation should follow these principles throughout the work.

## 1.1 Minimal blast radius

Do not rewrite the existing application.

The current project should remain structurally intact wherever possible:

```text
app.py
agent.py
prompt.py
llm_config.py
util.py
styles.css
```

Authentication should be added around the existing application rather than embedded throughout it.

## 1.2 Separation of responsibilities

The final system must maintain clear boundaries:

```text
Authentication
    ↓
Who is this user?

Application identity
    ↓
What internal user does this correspond to?

Conversation identity
    ↓
Which conversation/thread is this?

Zep
    ↓
What memory belongs to this user/conversation?
```

Authentication should not be implemented inside `agent.py`.

Zep should not be responsible for authenticating users.

Streamlit session state should not be treated as the source of truth for user identity.

## 1.3 Source of truth

The source of authenticated identity should be the validated authentication session provided by the authentication layer.

Do not trust:

- First name
- Last name
- User-entered `user_id`
- Client-supplied Zep user ID
- Random UUID generated at application startup
- Browser-provided identifiers by themselves

---

# 2. Current Problem

The current implementation has two identity-related problems.

## 2.1 Broken user identity

The current logic derives the user identity from a first-name/last-name combination.

Conceptually:

```python
user_id = generate_user_id(first_name, last_name)
```

This is not authentication and is not a safe identity boundary.

Example:

```text
User A
John Smith
    ↓
john-smith

User B
John Smith
    ↓
john-smith
```

Both users receive the same logical identity and can therefore collide in memory.

## 2.2 Session/thread identity bug

The current session initialization generates a new UUID for a session/thread.

Conceptually:

```python
uuid.uuid4()
```

This means the same human may receive:

```text
Login/session #1
    ↓
UUID-A
    ↓
Thread-A

Application/session restart

Login/session #2
    ↓
UUID-B
    ↓
Thread-B
```

The human is the same, but the system sees different identities.

This creates fragmented memory.

---

# 3. Target Architecture

The target architecture is:

```text
                         ┌─────────────────────┐
                         │     Streamlit UI    │
                         └──────────┬──────────┘
                                    │
                                    ▼
                         ┌─────────────────────┐
                         │   Auth Service      │
                         └──────────┬──────────┘
                                    │
                              Magic-link flow
                                    │
                                    ▼
                         ┌─────────────────────┐
                         │   Supabase Auth     │
                         └──────────┬──────────┘
                                    │
                              authenticated
                                user identity
                                    │
                                    ▼
                         ┌─────────────────────┐
                         │ Identity Mapping    │
                         └──────────┬──────────┘
                                    │
                              stable user_id
                                    │
                   ┌────────────────┴────────────────┐
                   ▼                                 ▼
             Streamlit state                    Zep user_id
                   │                                 │
                   ▼                                 ▼
              thread_id                       User memory
                   │                                 │
                   └────────────────┬────────────────┘
                                    ▼
                                 agent.py
                                    ▼
                                  LLM
```

The system must maintain three distinct identity concepts.

## 3.1 Authentication identity

The stable identity issued by the authentication provider:

```text
Supabase user.id
```

This answers:

> Who successfully authenticated?

## 3.2 Application identity

The internal identifier used by the application and Zep.

Recommended form:

```text
supabase:<supabase-user-uuid>
```

Example:

```text
supabase:8f6e0a2d-....
```

This creates an explicit namespace and avoids name-based identity.

## 3.3 Conversation identity

A separate identifier for a conversation:

```text
thread:<uuid>
```

A single user can have:

```text
User X
├── Thread A
├── Thread B
└── Thread C
```

The user identity stays stable while thread IDs change per conversation.

---

# 4. Recommended Project Structure

Add a small, isolated authentication subsystem.

Recommended structure:

```text
project/
│
├── app.py
├── agent.py
├── prompt.py
├── llm_config.py
├── util.py
├── styles.css
│
├── auth/
│   ├── __init__.py
│   ├── client.py
│   ├── config.py
│   ├── models.py
│   ├── service.py
│   ├── session.py
│   └── errors.py
│
├── memory/
│   ├── __init__.py
│   ├── identity.py
│   └── threads.py
│
├── ui/
│   ├── __init__.py
│   └── auth.py
│
├── tests/
│   ├── test_auth_identity.py
│   ├── test_auth_service.py
│   ├── test_session.py
│   └── test_memory_identity.py
│
├── .streamlit/
│   └── secrets.toml
│
├── pyproject.toml
└── README.md
```

Not every file must be introduced if the existing project structure already provides an equivalent abstraction.

The important rule is to preserve the project's established style.

---

# 5. Module Responsibilities

## 5.1 `auth/client.py`

Owns creation/configuration of the Supabase client.

Responsibilities:

- Read Supabase configuration.
- Construct the client.
- Provide the client to the auth service.

Must not contain:

- Zep logic.
- Agent logic.
- Streamlit widgets.
- Chat processing.

Conceptual interface:

```python
def get_supabase_client() -> Client:
    ...
```

Avoid a module-level authenticated client that can accidentally leak user-specific auth state between sessions.

---

# 6. `auth/config.py`

Centralize authentication configuration.

Suggested model:

```python
@dataclass(frozen=True)
class AuthConfig:
    supabase_url: str
    supabase_anon_key: str
    redirect_url: str
    allow_signup: bool
```

Configuration should be loaded from the application's existing secrets/configuration mechanism.

Avoid scattering:

```python
st.secrets["SUPABASE_URL"]
```

throughout the codebase.

---

# 7. `auth/models.py`

Introduce a small internal representation of an authenticated user.

Example:

```python
@dataclass(frozen=True)
class AuthenticatedUser:
    id: str
    email: str
```

Only include fields actually required by the application.

Do not expose the entire provider-specific user object throughout the codebase.

This prevents provider-specific details from leaking into unrelated modules.

---

# 8. `auth/errors.py`

Introduce a small authentication error hierarchy.

Example:

```python
class AuthError(Exception):
    pass


class AuthConfigurationError(AuthError):
    pass


class AuthRequestError(AuthError):
    pass


class AuthSessionError(AuthError):
    pass


class AuthCallbackError(AuthError):
    pass
```

The purpose is to let the UI show safe messages while preserving detailed internal diagnostics in logs.

Do not expose raw Supabase/provider exceptions to users.

---

# 9. `auth/service.py`

This should be the primary authentication business layer.

Responsibilities:

```text
request_magic_link()
get_current_user()
refresh_session()
handle_callback()
logout()
```

Conceptual interface:

```python
class AuthService:
    def request_magic_link(self, email: str) -> None:
        ...

    def get_current_user(self) -> AuthenticatedUser | None:
        ...

    def handle_callback(self, code: str) -> AuthenticatedUser:
        ...

    def logout(self) -> None:
        ...
```

`app.py` should call this service instead of directly interacting with Supabase throughout the application.

---

# 10. Magic-Link Flow

The intended flow is:

```text
User enters email
        ↓
validate input
        ↓
AuthService.request_magic_link()
        ↓
Supabase Auth
        ↓
email sent
        ↓
user clicks link
        ↓
redirect/callback
        ↓
validate/exchange authentication code
        ↓
authenticated session
        ↓
resolve application user
        ↓
enter application
```

The authentication provider should handle token generation and verification.

Do not create an ad-hoc authentication protocol in application code unless there is a strong, documented reason.

---

# 11. PKCE / Callback Handling

The magic-link flow should use the provider's supported secure flow rather than implementing custom token verification.

For a PKCE-style flow:

```text
Request magic link
        ↓
provider creates authentication transaction
        ↓
user clicks magic link
        ↓
redirect to application
        ↓
authorization code
        ↓
exchange code for session
        ↓
authenticated user
```

The callback handler should have a single purpose:

> Convert a valid authentication callback into an authenticated application session.

The callback handler must not initialize:

- Zep agents.
- LLM clients.
- Chat processing.
- Memory extraction.
- Unrelated application state.

---

# 12. Authentication Session vs Streamlit Session

Do not conflate these two concepts.

## Authentication session

Answers:

> Is this user authenticated, and who are they?

Source of truth:

```text
Supabase Auth
```

## Streamlit session state

Answers:

> What transient state does this running Streamlit session currently have?

It can cache values such as:

```python
st.session_state["authenticated_user"]
st.session_state["current_thread_id"]
```

but these values must originate from validated authentication state.

Never do:

```python
st.session_state["user_id"] = uuid.uuid4()
```

for identity.

The correct direction is:

```text
Supabase authenticated session
        ↓
AuthenticatedUser
        ↓
application user_id
        ↓
Streamlit state/cache
```

---

# 13. Identity Mapping

Create:

```text
memory/identity.py
```

with a single responsibility:

> Convert an authenticated application user into the stable identity expected by the memory system.

Conceptually:

```python
def get_app_user_id(user: AuthenticatedUser) -> str:
    return f"supabase:{user.id}"
```

This becomes the only supported route for generating the Zep user identity.

The old name-based identity generator should no longer participate in authentication or memory identity.

---

# 14. Migration From Existing `generate_user_id()`

Do not blindly remove the existing function if unrelated parts of the application use it.

Instead:

1. Find all callers.
2. Determine whether each call is security-sensitive.
3. Replace identity-sensitive calls first.
4. Preserve unrelated behavior temporarily if required.
5. Remove the old function only after all callers are migrated and tests pass.

Desired transition:

```text
Old:
first_name + last_name
        ↓
user_id
        ↓
Zep
```

to:

```text
Supabase authenticated user
        ↓
identity mapper
        ↓
stable application user_id
        ↓
Zep
```

This is a controlled migration rather than a broad rewrite.

---

# 15. Thread Architecture

Do not use the thread ID as the user ID.

Use:

```text
stable user_id
+
conversation-specific thread_id
```

Example:

```text
User X
│
├── thread:111
├── thread:222
└── thread:333
```

The user identity remains:

```text
supabase:<UUID>
```

while each conversation has its own thread.

---

# 16. Do Not Use One Permanent Thread Per User

Avoid:

```python
thread_id = f"session-{user_id}"
```

as the long-term design.

That forces:

```text
one user = one permanent conversation
```

which becomes difficult to extend.

Instead:

```text
User X
    ↓
multiple conversations
    ↓
shared user-level long-term memory
```

This separates conversational context from persistent memory.

---

# 17. Agent Integration

The agent should receive identity information as an explicit dependency.

Conceptually:

```python
agent = ZepConversableAgent(
    ...,
    zep_user_id=context.user_id,
    thread_id=context.thread_id,
)
```

The agent should not need to know how the user authenticated.

It only needs:

```text
Who owns the memory?
Which conversation is active?
```

This keeps authentication out of `agent.py`.

---

# 18. Optional `UserContext`

For clean dependency passing, introduce:

```python
@dataclass(frozen=True)
class UserContext:
    user_id: str
    thread_id: str
```

Then:

```python
context = UserContext(
    user_id=app_user_id,
    thread_id=current_thread_id,
)
```

Pass this context into components that require identity.

This prevents identity values from becoming scattered function parameters.

---

# 19. Zep Identity Rules

From this implementation onward:

> Every Zep operation involving user memory must use the authenticated application's stable `user_id`.

Never use:

```python
user_id = request_payload["user_id"]
```

or a user ID supplied by the UI.

Correct conceptual flow:

```text
authenticated session
        ↓
server-resolved user
        ↓
stable application user_id
        ↓
Zep
```

The client must not be able to select another user's memory identity.

---

# 20. Thread Authorization

A client-provided thread ID is not sufficient authorization.

If the application later supports multiple persisted conversations, the system should be able to verify:

```text
thread_id
    ↓
belongs to authenticated user?
    ↓
YES → allow
NO  → deny
```

If a persistent application database already exists, store conversation ownership there.

Example:

```text
conversations
--------------------------
id
user_id
created_at
title
```

Do not introduce an entirely new database only for this feature if the current project has no need for one. However, the architecture must leave room for explicit thread ownership verification.

---

# 21. Signup Policy

Decide explicitly whether new email addresses can create users.

## Open signup

```text
Unknown email
    ↓
Allow account creation
```

Suitable for a public demo.

## Closed signup

```text
Unknown email
    ↓
Do not create account
```

Suitable for a private/internal deployment.

Make the policy configurable rather than hardcoding it.

Example:

```text
AUTH_ALLOW_SIGNUP=true
```

or equivalent application configuration.

---

# 22. Email Normalization

Before sending the magic link:

```python
email = email.strip().lower()
```

Reject:

- Empty email.
- Invalidly structured input.
- Excessively long input.

Do not implement a giant custom email regex.

The goal is basic normalization and validation; the authentication provider remains responsible for authentication semantics.

---

# 23. Account Enumeration Protection

Do not reveal whether an email address belongs to an existing account.

Avoid:

```text
"Account does not exist."
```

Prefer a generic response:

```text
"If this email is eligible, we'll send a sign-in link."
```

This prevents attackers from using the login screen to discover registered accounts.

---

# 24. Rate Limiting / Abuse Protection

The magic-link request path is abuse-sensitive.

Add or use controls for:

```text
per-email cooldown
+
per-IP throttling
+
reasonable request limits
```

Do not create a complex distributed rate-limiter as part of this task unless required by the deployment architecture.

The important requirement is that repeated requests cannot be used to spam a user's inbox or create uncontrolled provider cost.

---

# 25. Secrets and Sensitive Data

Keep credentials in the existing secrets/configuration mechanism.

Examples:

```text
SUPABASE_URL
SUPABASE_ANON_KEY
ZEP_API_KEY
LLM_API_KEY
```

Never log or render:

- Access tokens.
- Refresh tokens.
- Magic-link tokens.
- Authorization codes.
- Authorization headers.
- Provider secrets.

Never dump the full secrets/configuration object to logs or the UI.

---

# 26. Redirect URL Configuration

Make the authentication callback/redirect URL explicit.

Development:

```text
http://localhost:8501
```

Production:

```text
https://your-production-domain.example
```

Do not allow arbitrary redirect URLs supplied by the user.

Configure allowed redirect destinations in the authentication provider.

---

# 27. Email Delivery

For development, use the provider's development email mechanism.

For production, configure a dedicated/custom SMTP provider appropriate for the deployment.

Do not block core implementation on email branding or production SMTP setup.

The order should be:

```text
authentication logic
        ↓
callback
        ↓
session
        ↓
identity
        ↓
tests
        ↓
email template / production delivery
```

---

# 28. Error Handling

Every failure mode must result in:

1. Safe user-facing message.
2. Useful internal diagnostic log.
3. No token/secret leakage.
4. No infinite retry loops.
5. No corrupted authentication state.

Examples:

```text
AuthConfigurationError
    ↓
"Authentication is temporarily unavailable."
```

while internal logs contain the actual diagnostic information.

---

# 29. Required Edge Cases

The implementation must explicitly handle these cases.

## Input

- Empty email.
- Whitespace-only email.
- Malformed email.
- Uppercase email.
- Leading/trailing whitespace.
- Excessively long input.

## Magic-link lifecycle

- Successful request.
- Repeated request.
- Rate limited request.
- Expired link.
- Already-consumed link.
- Invalid token/code.
- Incorrect callback state.
- User clicks an old link after requesting a newer one.
- User opens the link in another browser.
- User clicks the link multiple times.

## Session lifecycle

- Fresh authenticated session.
- Session restoration.
- Session refresh.
- Session expiry.
- Invalid/corrupted session.
- Logout.
- Browser refresh.
- Streamlit rerun.
- New Streamlit tab.
- Authentication provider unavailable.

## User isolation

- Two users with the same name.
- Two users with similar emails.
- Same user logging in on two devices.
- Same user starting multiple conversations.
- User attempting to access another user's thread.
- User attempting to provide another user's `user_id`.

## Application behavior

- Existing chat still works after authentication.
- Existing agent still initializes correctly.
- Existing Zep functionality continues to work.
- Existing LLM behavior remains unchanged.
- Existing UI remains unchanged except for the auth layer.

---

# 30. Testing Strategy

Authentication and identity must be tested before UI work begins.

## 30.1 Identity tests

Verify:

```text
same authenticated user
    → same application user_id
```

```text
different authenticated users
    → different application user_ids
```

```text
name changes
    → identity remains unchanged
```

```text
email normalization
    → consistent behavior
```

## 30.2 Authentication tests

Test:

- Magic-link request.
- Invalid email.
- Provider failure.
- Callback success.
- Callback failure.
- Expired callback.
- Replay callback.
- Logout.
- Session expiry.

## 30.3 Memory isolation tests

Critical scenario:

```text
User A logs in
    ↓
"My favorite color is blue."
    ↓
memory stored

User A logs out

User A logs in again
    ↓
"What is my favorite color?"
    ↓
Expected: "Blue"
```

Then:

```text
User B logs in
    ↓
"What is my favorite color?"
    ↓
Expected: User A's "Blue" memory is NOT visible
```

## 30.4 Thread tests

Verify:

```text
User A
    ↓
Thread 1

User A
    ↓
Thread 2

same stable user_id
different thread IDs
```

Ensure the new thread does not accidentally create a new user identity.

## 30.5 Regression tests

Run all pre-existing tests.

Then verify the existing application manually:

- Chat.
- Memory retrieval.
- Memory writes.
- LLM calls.
- Streaming behavior.
- Existing UI.
- Existing configuration.

---

# 31. UI Implementation Comes Last

Do not start with the UI.

The implementation order must be:

```text
Authentication core
        ↓
identity mapping
        ↓
memory/thread fixes
        ↓
tests
        ↓
UI
```

The authentication UI should be isolated in:

```text
ui/auth.py
```

Suggested functions:

```python
def render_login():
    ...

def render_check_email():
    ...

def render_authenticated_header(user):
    ...
```

---

# 32. Login UI

Keep it intentionally minimal.

Conceptual design:

```text
┌─────────────────────────────────┐
│         Longview AI             │
│                                 │
│  Enter your email to continue   │
│                                 │
│  [ you@example.com            ] │
│                                 │
│  [      Send magic link       ] │
│                                 │
│  We'll email you a secure       │
│  sign-in link.                  │
└─────────────────────────────────┘
```

Do not redesign the existing application.

---

# 33. Check-Email State

After a successful request:

```text
┌─────────────────────────────────┐
│       Check your email          │
│                                 │
│ We sent a sign-in link to       │
│ j***@example.com                │
│                                 │
│ The link is single-use and      │
│ expires shortly.                │
│                                 │
│ [ Send again ]                  │
└─────────────────────────────────┘
```

Avoid exposing more email information than necessary.

---

# 34. Authenticated Header

Once logged in, keep the UI small:

```text
┌──────────────────────────────────┐
│ Longview AI            Logout    │
└──────────────────────────────────┘
```

Optionally display a minimally identifying email:

```text
j***@example.com
```

Do not make authentication UI dominate the application.

---

# 35. `app.py` Responsibilities After Integration

The top-level application should be easy to understand.

Conceptually:

```python
def main():
    auth = get_auth_service()

    user = auth.get_current_user()

    if user is None:
        render_login(auth)
        return

    context = build_user_context(user)

    render_authenticated_app(context)
```

`app.py` orchestrates.

It should not contain:

- token handling internals.
- provider-specific authentication mechanics.
- Zep identity generation details.
- duplicated authentication state transitions.

---

# 36. Safe Migration Strategy

The implementation should be performed as small, logically isolated changes.

Recommended sequence:

## Phase 0 — Repository analysis

Inspect:

- Current identity generation.
- All callers of `generate_user_id()`.
- Current session initialization.
- Current thread creation.
- Current Zep initialization.
- Current agent constructor.
- Existing Streamlit state.
- Existing secrets/configuration.
- Existing tests.

Make no behavioral changes yet.

## Phase 1 — Authentication dependency/configuration

Add the provider dependency and configuration support.

No UI changes.

## Phase 2 — Authentication core

Implement:

```text
auth/client.py
auth/config.py
auth/models.py
auth/errors.py
auth/service.py
auth/session.py
```

Test independently.

## Phase 3 — Stable identity

Implement:

```text
memory/identity.py
```

Replace security-sensitive uses of the name-based identity.

## Phase 4 — Thread/memory correction

Replace session-generated user identity with:

```text
authenticated stable user_id
```

while generating conversation-specific thread IDs.

## Phase 5 — Agent integration

Pass the stable identity/context into the existing agent.

Do not rewrite unrelated memory or LLM logic.

## Phase 6 — Security/regression tests

Test:

- Authentication.
- Identity.
- Memory isolation.
- Session persistence.
- Thread behavior.
- Existing application behavior.

## Phase 7 — UI

Only after the backend/core implementation is stable, add:

```text
login UI
check-email UI
authenticated header
logout UI
```

## Phase 8 — Final regression

Run the full test suite and manually verify the real application.

---

# 37. Things Explicitly Out of Scope

Do not expand this implementation into:

- Password authentication.
- Social/OAuth providers.
- MFA.
- User profile redesign.
- Subscription/billing.
- General UI redesign.
- Rewriting the agent architecture.
- Rewriting Zep integration.
- Migrating to a new frontend framework.
- Introducing a new database solely for authentication unless necessary.
- Rebuilding the existing memory system.
- General codebase cleanup unrelated to authentication.

The task is strictly:

```text
Magic-link authentication
+
stable user identity
+
memory/thread identity fix
+
auth-related security
+
auth UI
```

---

# 38. Definition of Done

The feature is not complete until all of these are true.

## Authentication

- [ ] User can request a magic link.
- [ ] User can successfully authenticate.
- [ ] Callback is validated safely.
- [ ] Session is restored correctly.
- [ ] Logout works.
- [ ] Expired links fail gracefully.
- [ ] Replay/consumed links fail safely.
- [ ] Invalid callbacks fail safely.
- [ ] Provider failures are handled.

## Identity

- [ ] Name-based identity is no longer used for security/memory identity.
- [ ] Authenticated users receive stable application IDs.
- [ ] Same user receives the same application ID across sessions.
- [ ] Different users receive different application IDs.
- [ ] Client cannot arbitrarily select another user's identity.

## Memory

- [ ] Same user retains memory across sessions.
- [ ] Different users cannot access each other's memory.
- [ ] User identity is independent from thread identity.
- [ ] New conversations create independent thread IDs.
- [ ] Existing Zep behavior remains functional.

## Security

- [ ] Secrets are not logged.
- [ ] Access/refresh tokens are not logged.
- [ ] Magic-link tokens/codes are not logged.
- [ ] Login responses do not expose account existence.
- [ ] Magic-link abuse/rate limiting is considered.
- [ ] Redirect URLs are explicitly configured.
- [ ] User-controlled IDs are not trusted for authorization.

## Compatibility

- [ ] Existing chat functionality still works.
- [ ] Existing agent functionality still works.
- [ ] Existing LLM functionality still works.
- [ ] Existing memory functionality still works.
- [ ] Existing configuration remains compatible where possible.
- [ ] Existing tests continue to pass.

## UI

- [ ] Login UI exists only after core auth implementation.
- [ ] Check-email state is clear.
- [ ] Logout is available when authenticated.
- [ ] Existing application UI is otherwise unchanged.

---

# 39. Final Architecture Checklist

Before merging, verify that the system looks conceptually like this:

```text
                    ┌──────────────────┐
                    │    Streamlit     │
                    └────────┬─────────┘
                             │
                             ▼
                    ┌──────────────────┐
                    │   AuthService    │
                    └────────┬─────────┘
                             │
                    ┌────────▼─────────┐
                    │  Supabase Auth   │
                    │   Magic Link     │
                    └────────┬─────────┘
                             │
                       authenticated
                           identity
                             │
                             ▼
                    ┌──────────────────┐
                    │ Identity Mapper  │
                    └────────┬─────────┘
                             │
                      stable user_id
                             │
                ┌────────────┴────────────┐
                ▼                         ▼
             Zep user                 thread_id
             memory               per conversation
                │                         │
                └────────────┬────────────┘
                             ▼
                           Agent
                             ▼
                            LLM
```

The central architectural rule is:

> **Authentication identifies the human. Identity mapping gives the application a stable user identity. Thread IDs identify conversations. Zep stores memory. Streamlit renders and orchestrates.**

This keeps the implementation secure, testable, maintainable, and isolated from unrelated parts of the existing application.
