# Magic-Link Authentication Feature — Implementation Specification

## Purpose

Implement **passwordless email magic-link authentication** in the existing Streamlit + Zep application without rewriting or destabilizing unrelated functionality.

This feature must:

1. Replace the current name-based user identity with a real authenticated identity.
2. Use **Supabase Auth** as the authentication authority.
3. Use **Resend as SMTP delivery only** for Supabase Auth emails.
4. Use a **server-readable `token_hash` magic-link flow** instead of relying on URL fragments.
5. Persist a stable authenticated application/Zep user identity across Streamlit sessions.
6. Separate **user identity** from **conversation/thread identity**.
7. Prevent users from accessing another user's memory.
8. Add authentication UI **only after the core implementation is complete and tested**.
9. Preserve all existing application behavior outside this feature.

---

# 1. Scope

## In scope

Only implement:

- Supabase Auth integration.
- Passwordless email magic-link authentication.
- Resend SMTP configuration/integration through Supabase.
- Magic-link email template using `{{ .TokenHash }}`.
- Callback processing using `token_hash`.
- Supabase session establishment/restoration.
- Stable authenticated application user identity.
- Zep user identity migration.
- Separation of user identity and conversation/thread ID.
- Authentication-related session handling.
- Logout.
- Authentication error handling.
- Authentication security/abuse handling.
- Regression tests for this feature.
- Minimal authentication UI.
- Authentication-specific configuration/documentation.

## Out of scope

Do **not**:

- Rewrite the agent architecture.
- Rewrite the Zep memory system.
- Rewrite the LLM layer.
- Redesign the existing chat UI.
- Replace Streamlit.
- Replace Supabase.
- Replace Zep.
- Add Google/GitHub OAuth.
- Add password authentication.
- Add MFA.
- Introduce unrelated refactors.
- Rename unrelated modules.
- Clean up unrelated technical debt.

The implementation must remain narrowly scoped to authentication and the identity/memory problem.

---

# 2. Current Problems Being Fixed

## 2.1 Name-based identity

The existing application derives identity from first/last name.

Example:

```text
John Smith
    ↓
john-smith
```

This is unsafe because two different people can provide the same name.

The new implementation must never use:

```text
first_name + last_name
```

as the authenticated or memory identity.

## 2.2 Session-generated identity

The existing implementation can create a new UUID when a Streamlit session starts.

That causes:

```text
Same human
   ↓
Session A → UUID A → memory/thread A

Same human later
   ↓
Session B → UUID B → memory/thread B
```

The user appears to be a different person every time a new session is created.

The new implementation must use:

```text
Authenticated Supabase user
        ↓
stable application user ID
```

and create separate IDs only for individual conversations.

---

# 3. Updated Target Architecture

```text
                                  USER
                                    │
                             enters email
                                    │
                                    ▼
                         ┌────────────────────┐
                         │   Streamlit UI     │
                         └─────────┬──────────┘
                                   │
                           request magic link
                                   │
                                   ▼
                         ┌────────────────────┐
                         │   Supabase Auth    │
                         │                    │
                         │ User identity      │
                         │ Magic-link token   │
                         │ Session            │
                         │ Stable UUID        │
                         └─────────┬──────────┘
                                   │
                              SMTP delivery
                                   │
                                   ▼
                         ┌────────────────────┐
                         │      Resend        │
                         │                    │
                         │ Email delivery     │
                         └─────────┬──────────┘
                                   │
                                   ▼
                              USER EMAIL
                                   │
                           clicks magic link
                                   │
                                   ▼
                  https://APP/auth/callback
                      ?token_hash=...
                      &type=email
                                   │
                                   ▼
                         ┌────────────────────┐
                         │ Callback Resolver  │
                         │                    │
                         │ Read token_hash    │
                         │ verify_otp()       │
                         │ Create session     │
                         │ Clear callback URL │
                         └─────────┬──────────┘
                                   │
                         authenticated user
                                   │
                                   ▼
                         ┌────────────────────┐
                         │ Identity Mapper    │
                         │                    │
                         │ supabase:<UUID>    │
                         └─────────┬──────────┘
                                   │
                    ┌──────────────┴──────────────┐
                    │                             │
                    ▼                             ▼
              ZEP USER ID                   THREAD ID
                    │                      per conversation
                    ▼                             │
             Long-term memory                     │
                    │                             │
                    └──────────────┬──────────────┘
                                   ▼
                                AGENT
                                   ▼
                                  LLM
```

## Responsibility boundaries

| Component | Responsibility |
|---|---|
| Streamlit | UI, orchestration, callback entry point |
| Supabase Auth | Authentication, users, magic-link token, session |
| Resend | SMTP email delivery only |
| Identity layer | Stable application/Zep user identity |
| Zep | Persistent memory |
| Thread ID | Current conversation identity |
| Agent | Existing application behavior |
| LLM | Existing model behavior |

### Core rule

> Supabase proves who the user is. Resend delivers the authentication email. Streamlit handles the callback. The identity layer maps the authenticated user to a stable application/Zep identity. Zep stores memory. Thread IDs identify conversations.

---

# 4. Identity Model

The implementation must maintain three separate concepts.

## 4.1 Authentication identity

The provider-issued Supabase user UUID:

```text
supabase_user.id
```

This answers:

> Who successfully authenticated?

## 4.2 Application identity

Create a stable application/Zep user ID:

```text
supabase:<supabase_user.id>
```

Example:

```text
supabase:b8d2c5e8-....
```

This is the identity used by application memory operations.

## 4.3 Conversation identity

Each conversation gets a separate thread ID:

```text
thread:<uuid>
```

Example:

```text
supabase:b8d2c5e8-....
    ├── thread:111
    ├── thread:222
    └── thread:333
```

Never use a thread ID as a user ID.

Never generate a new user ID when creating a new conversation.

---

# 5. Recommended Project Structure

Use the existing project structure wherever possible.

Add only the smallest clean authentication boundary required:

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
│   ├── callback.py
│   ├── session.py
│   └── errors.py
│
├── memory/
│   ├── __init__.py
│   └── identity.py
│
├── ui/
│   ├── __init__.py
│   └── auth.py
│
└── tests/
    ├── test_auth_service.py
    ├── test_auth_callback.py
    ├── test_auth_identity.py
    ├── test_auth_session.py
    └── test_memory_isolation.py
```

If the repository already has equivalent modules, extend those instead of duplicating abstractions.

Do not force this exact tree if it conflicts with the existing project style.

---

# 6. Configuration

Add only authentication-specific configuration.

Example:

```env
SUPABASE_URL=https://<project-ref>.supabase.co
SUPABASE_ANON_KEY=sb_publishable_...
AUTH_REDIRECT_URL=http://localhost:8501/auth/callback
AUTH_ALLOW_SIGNUP=true
AUTH_OTP_COOLDOWN_SECONDS=45
```

Do not place the Resend SMTP password/API key in the application `.env` solely for this feature.

Resend credentials belong in the **Supabase SMTP configuration**.

The Supabase secret/service-role key must not be used by the client-side Streamlit authentication flow.

---

# 7. Supabase Configuration

## 7.1 Authentication authority

Keep Supabase as the authentication provider.

Do not move authentication logic to Resend.

## 7.2 Custom SMTP

Configure Resend as the SMTP provider inside Supabase.

Conceptually:

```text
Supabase Auth
      ↓
SMTP
      ↓
Resend
      ↓
User inbox
```

The Streamlit application should not send authentication emails directly through Resend.

---

# 8. Resend Configuration

Configure Resend as the mail transport used by Supabase.

Use the actual credentials supplied by Resend.

Do not commit these values.

Ensure the sender address/domain is valid and verified according to the Resend setup.

Authentication email tracking must be disabled where link rewriting could alter the magic-link URL.

---

# 9. Magic-Link Email Template

After custom SMTP is enabled, configure the Supabase Magic Link/OTP email template.

For local development:

```html
<h2>Sign in to Longview AI</h2>

<p>Click below to securely sign in.</p>

<p>
  <a href="http://localhost:8501/auth/callback?token_hash={{ .TokenHash }}&type=email">
    Sign in
  </a>
</p>

<p>This link is single-use and expires shortly.</p>

<p>If you did not request this email, you can safely ignore it.</p>
```

## Important

Use `{{ .TokenHash }}`.

Do not depend on:

```text
#access_token=...
```

because URL fragments are not sent to the HTTP server.

The new flow must produce:

```text
/auth/callback?token_hash=...&type=email
```

so Streamlit can process the callback.

For production, replace the localhost URL with the deployed application's callback URL.

---

# 10. Authentication Package Responsibilities

## `auth/config.py`

Own configuration.

Example:

```python
from dataclasses import dataclass


@dataclass(frozen=True)
class AuthConfig:
    supabase_url: str
    supabase_anon_key: str
    redirect_url: str
    allow_signup: bool
    otp_cooldown_seconds: int
```

Do not read environment variables directly from every module.

## `auth/client.py`

Own Supabase client creation.

Example:

```python
def create_supabase_client(url: str, anon_key: str):
    ...
```

Do not put Zep or agent logic here.

## `auth/models.py`

Create a provider-independent user model.

Example:

```python
from dataclasses import dataclass


@dataclass(frozen=True)
class AuthenticatedUser:
    id: str
    email: str
```

Do not pass the full provider-specific user object throughout the application unless necessary.

## `auth/errors.py`

Define focused errors:

```python
class AuthError(Exception):
    pass


class AuthConfigurationError(AuthError):
    pass


class MagicLinkRequestError(AuthError):
    pass


class MagicLinkCallbackError(AuthError):
    pass


class AuthSessionError(AuthError):
    pass
```

---

# 11. Authentication Service

`auth/service.py` should expose the main authentication operations.

Conceptual interface:

```python
class AuthService:
    def request_magic_link(self, email: str) -> None:
        ...

    def get_current_user(self) -> AuthenticatedUser | None:
        ...

    def logout(self) -> None:
        ...
```

The service owns authentication behavior.

`app.py` should not contain duplicated provider logic.

---

# 12. Callback Resolver

`auth/callback.py` owns token-hash callback processing.

Conceptual flow:

```python
def resolve_callback() -> bool:
    token_hash = st.query_params.get("token_hash")
    token_type = st.query_params.get("type")

    if not token_hash:
        return False

    if token_type != "email":
        raise MagicLinkCallbackError(
            "Invalid authentication callback."
        )

    try:
        supabase.auth.verify_otp(
            {
                "token_hash": token_hash,
                "type": "email",
            }
        )
    except Exception as exc:
        logger.exception("Magic-link verification failed")
        raise MagicLinkCallbackError(
            "This sign-in link is invalid or has expired."
        ) from exc

    st.query_params.clear()

    return True
```

Adapt the exact syntax to the installed Supabase Python SDK version.

## Security requirements

Never log:

```text
token_hash
access_token
refresh_token
authorization_code
```

Only log safe metadata such as event type and authenticated user ID after successful authentication.

---

# 13. Critical `app.py` Ordering

Callback processing must happen **before** checking whether a user is authenticated.

Correct:

```python
def main():
    auth = get_auth_service()

    # 1. Resolve one-time magic-link callback.
    auth.resolve_callback()

    # 2. Resolve authenticated user.
    user = auth.get_current_user()

    # 3. Only show login if authentication is still absent.
    if user is None:
        render_login(auth)
        return

    # 4. Build identity/context.
    context = build_user_context(user)

    # 5. Run the existing authenticated application.
    render_authenticated_app(context)
```

Incorrect:

```python
user = auth.get_current_user()

if user is None:
    render_login()
    return

auth.resolve_callback()
```

The incorrect ordering causes the exact silent login bounce this feature is intended to fix.

---

# 14. Session Handling

`auth/session.py` should manage application-level auth state.

Responsibilities:

- Resolve current Supabase session.
- Cache the authenticated user in Streamlit state if useful.
- Refresh/restore session as required by the current SDK implementation.
- Perform logout.
- Clear authentication-specific state.

Do not use:

```python
uuid.uuid4()
```

as the user identity anymore.

---

# 15. Streamlit State Rule

Use Streamlit state only as a local application cache.

For example:

```python
st.session_state["authenticated_user"]
```

and:

```python
st.session_state["current_thread_id"]
```

But the source of `authenticated_user` must be the validated Supabase session.

Correct:

```text
Supabase authenticated session
        ↓
AuthenticatedUser
        ↓
Streamlit session state
```

Incorrect:

```text
uuid.uuid4()
        ↓
st.session_state["user_id"]
        ↓
pretend user is authenticated
```

---

# 16. Stable Zep Identity

Create:

```text
memory/identity.py
```

Example:

```python
def to_zep_user_id(user: AuthenticatedUser) -> str:
    return f"supabase:{user.id}"
```

This function should become the canonical mapping.

All memory-related identity should use it.

Do not use:

- name
- email string
- session UUID
- client-provided user ID

as the canonical identity.

---

# 17. Thread Identity

The application may continue creating a UUID for a **conversation**.

This is valid:

```python
thread_id = f"thread:{uuid.uuid4()}"
```

This is not valid:

```python
user_id = uuid.uuid4()
```

Correct:

```text
Stable user
    ↓
multiple thread IDs
```

Example:

```text
supabase:abc123
    ├── thread:1
    ├── thread:2
    └── thread:3
```

---

# 18. User Context

Use a small context object to carry identity where needed.

Example:

```python
from dataclasses import dataclass


@dataclass(frozen=True)
class UserContext:
    user_id: str
    thread_id: str
```

Then:

```python
context = UserContext(
    user_id=to_zep_user_id(user),
    thread_id=current_thread_id,
)
```

Pass this into existing agent/memory components.

Do not make `agent.py` responsible for authentication.

---

# 19. Agent Integration

Modify the existing agent only at the identity boundary.

Before:

```text
agent
  ↓
generated session/name ID
  ↓
Zep
```

After:

```text
authenticated user
  ↓
UserContext
  ↓
existing agent
  ↓
Zep
```

The existing agent logic, prompting, LLM calls, and memory behavior should remain unchanged unless an identity parameter must be updated.

---

# 20. Memory Isolation Rules

Every user-memory operation must derive identity from the authenticated session.

Never trust:

```python
request["user_id"]
```

from a client.

Correct:

```text
Authenticated Supabase session
        ↓
server-resolved user
        ↓
stable Zep user ID
        ↓
Zep
```

A user must not be able to choose another user's memory identity.

---

# 21. Thread Isolation

For the existing application, keep the current thread mechanism where possible.

The requirement is that the thread is associated with the authenticated user.

Never allow:

```text
User B
  ↓
submit User A's thread ID
  ↓
access User A's memory
```

If the project already has a persistent conversation store, enforce:

```text
thread_id belongs to authenticated user_id
```

If no persistent conversation store exists yet, do not introduce a separate database solely for this feature unless it is required by the current architecture.

---

# 22. Signup Policy

Make this explicit:

```env
AUTH_ALLOW_SIGNUP=true
```

If enabled:

```text
Unknown email
    ↓
allow first-time account creation
```

If disabled:

```text
Unknown email
    ↓
do not create account
```

Avoid leaking whether an email address exists.

User-facing response should remain generic.

---

# 23. Input Validation

Before requesting a magic link:

```python
email = email.strip().lower()
```

Reject:

- empty email
- whitespace-only input
- clearly malformed values
- excessively long values

Do not create a large custom regex.

---

# 24. Rate Limiting

Keep/enforce the existing cooldown configuration:

```env
AUTH_OTP_COOLDOWN_SECONDS=45
```

At minimum:

- Prevent repeated immediate requests.
- Disable the button while cooldown is active.
- Prevent UI-only bypass if practical.
- Handle provider rate-limit errors gracefully.

The user should see:

```text
Please wait about 45 seconds before requesting another link.
```

---

# 25. Account Enumeration

Do not reveal whether an account already exists.

Prefer:

```text
If this email is eligible, we'll send a sign-in link.
```

Avoid:

```text
No account exists for this email.
```

---

# 26. Error Handling

Map internal failures to safe user-facing messages.

Examples:

## Invalid/expired link

```text
This sign-in link is invalid or has expired.
Please request a new link.
```

## Authentication provider unavailable

```text
Authentication is temporarily unavailable.
Please try again shortly.
```

## Email request rate-limited

```text
Please wait before requesting another sign-in link.
```

Do not display provider stack traces or raw SMTP errors.

---

# 27. Required Edge Cases

The implementation must handle:

## Magic link

- Empty email.
- Invalid email format.
- Successful request.
- Repeated requests.
- Rate-limited requests.
- Expired link.
- Already-used link.
- Invalid token hash.
- Wrong token type.
- Malformed callback.
- User opens an old link.
- User clicks the link twice.
- User opens the link in another browser.
- User refreshes the callback page.

## Session

- First login.
- Existing session.
- Streamlit rerun.
- Browser refresh.
- New Streamlit tab.
- Session expiry.
- Logout.
- Invalid session.
- Provider outage.

## Identity

- Same user logs in again.
- Two users share the same name.
- User changes email.
- Two users use similar names.
- User attempts to provide another user's user ID.
- User attempts to access another user's thread.

## Existing app

- Chat still works.
- Agent still works.
- Zep still works.
- LLM calls still work.
- Existing memory retrieval still works.
- Existing memory writes still work.

---

# 28. UI Implementation Order

Do **not** begin by modifying the visual interface.

The implementation order must be:

```text
1. Supabase/Resend configuration
2. Auth core
3. Callback
4. Session
5. Stable identity
6. Thread/memory correction
7. Tests
8. Authentication UI
9. Final regression
```

This prevents UI work from hiding backend authentication problems.

---

# 29. Authentication UI

Add only the minimum UI required.

## Login

```text
Longview AI

Enter your email to continue.

[ user@example.com ]

[ Send magic link ]

We'll email you a secure sign-in link.
```

## Check email

```text
Check your email

We sent a sign-in link to j***@gmail.com.

This link is single-use and expires shortly.

[ Send again ]
```

## Authenticated

Keep the existing application UI.

Only add a small logout control:

```text
Longview AI                         Logout
```

Do not redesign unrelated screens.

---

# 30. Callback UI / Error Handling

If callback verification fails:

```text
Sign-in link unavailable

This link is invalid or expired.

[ Send a new link ]
```

Do not send the user into an infinite login/check-email loop.

The callback failure must be explicit.

---

# 31. Query Parameter Cleanup

After processing:

```text
/auth/callback?token_hash=...&type=email
```

must not remain visible after authentication.

Clear the query parameters immediately after successful processing.

Do not persist the token hash.

Do not place it in:

```text
st.session_state
logs
database
analytics
```

---

# 32. Tests

Keep the current test suite passing.

Add focused tests.

## `test_auth_service.py`

Test:

- Magic-link request.
- Normalized email.
- Empty email.
- Rate limit behavior.
- Provider failure.

## `test_auth_callback.py`

Test:

- No callback params.
- Valid `token_hash`.
- `type=email`.
- Invalid type.
- Invalid token.
- Expired token.
- Provider failure.
- Query cleanup.
- No token logging.

## `test_auth_identity.py`

Test:

```text
same Supabase UUID
→ same Zep user ID
```

```text
different Supabase UUIDs
→ different Zep IDs
```

```text
same first/last name
→ different Zep IDs
```

## `test_auth_session.py`

Test:

- authenticated user restored.
- no authenticated user.
- logout.
- session failure.

## `test_memory_isolation.py`

Critical test:

```text
User A
  ↓
writes memory

User A logs out
  ↓
logs in again
  ↓
memory still available
```

Then:

```text
User B
  ↓
same memory query
  ↓
User A's memory is NOT returned
```

---

# 33. Manual End-to-End Test

Run this after the automated tests.

## Test 1 — First login

```text
1. Start Streamlit.
2. Enter email.
3. Click Send magic link.
4. Receive email from Supabase through Resend.
5. Click sign-in link.
6. Verify URL contains:
   ?token_hash=...&type=email
7. Verify callback succeeds.
8. Verify URL is cleaned.
9. Verify application opens.
```

## Test 2 — Persistence

```text
1. Send a chat message.
2. Store/retrieve memory.
3. Logout.
4. Log in again.
5. Verify user identity is unchanged.
6. Verify memory remains available.
```

## Test 3 — Isolation

```text
1. Login as User A.
2. Create a distinct memory.
3. Logout.
4. Login as User B.
5. Request the same information.
6. Confirm User A's memory is not visible.
```

## Test 4 — Conversation separation

```text
1. Login as User A.
2. Start conversation A.
3. Start conversation B.
4. Verify:
   same user_id
   different thread IDs
```

---

# 34. Non-Breaking Change Rules

During implementation:

## Do

- Reuse existing functions where possible.
- Preserve public function signatures unless necessary.
- Add small adapters instead of rewriting modules.
- Keep existing tests running after each change.
- Change only identity/authentication call sites.
- Follow the project's existing formatting and naming conventions.

## Do not

- Rewrite the agent.
- Rewrite Zep integration.
- Rewrite prompts.
- Rewrite LLM configuration.
- Replace the existing UI.
- Rename unrelated files.
- Introduce unrelated dependencies.
- Mix authentication logic into business logic.
- Remove old code until all references are verified.

---

# 35. Implementation Sequence

Follow this sequence exactly.

## Step 1 — Inspect

Identify:

```text
current user ID generation
current Streamlit session initialization
current thread initialization
current Zep user/thread usage
current agent constructor
current secrets/configuration
current tests
```

Do not modify anything yet.

## Step 2 — Configure Supabase

Verify:

```text
Supabase URL
Publishable key
Auth settings
Redirect URL
```

Do not use a Supabase secret/service-role key in the application authentication flow.

## Step 3 — Configure Resend

Configure Resend as Supabase SMTP.

Do not integrate Resend directly into the Streamlit auth code.

## Step 4 — Configure Magic Link

Change the Supabase Magic Link template to use:

```text
{{ .TokenHash }}
```

and a server-readable callback URL.

## Step 5 — Implement auth package

Add/extend:

```text
client.py
config.py
models.py
errors.py
service.py
callback.py
session.py
```

## Step 6 — Wire callback before login rendering

Ensure:

```text
resolve callback
    ↓
get current user
    ↓
if no user → login
```

## Step 7 — Replace security-sensitive identity generation

Map:

```text
Supabase UUID
    ↓
supabase:<UUID>
```

## Step 8 — Separate thread ID

Keep:

```text
user_id = stable
thread_id = per conversation
```

## Step 9 — Update agent integration minimally

Pass stable identity/thread context into existing code.

## Step 10 — Add tests

Run unit/integration tests.

## Step 11 — Add authentication UI

Only now modify the UI.

## Step 12 — Full regression

Run all existing tests plus the new auth tests and perform manual end-to-end testing.

---

# 36. Final Acceptance Criteria

The feature is complete only when:

```text
AUTH
[ ] Supabase remains the authentication authority.
[ ] Resend is used only as SMTP delivery.
[ ] Magic-link email uses {{ .TokenHash }}.
[ ] Streamlit receives token_hash in query parameters.
[ ] Callback calls the appropriate Supabase OTP verification flow.
[ ] Authenticated session is established.
[ ] Callback query parameters are cleared.
[ ] Same user retains the same stable application ID.
[ ] Name-based identity is no longer security-sensitive.
[ ] Same user retains memory across sessions.
[ ] Different users have isolated memory.
[ ] User ID and thread ID are separate.
[ ] New conversations do not create new users.
[ ] Logout works.
[ ] Expired/replayed links fail safely.
[ ] Authentication errors are visible and actionable.
[ ] Tokens and secrets are never logged.
[ ] Rate limiting/cooldown is enforced.
[ ] Account enumeration is avoided.
[ ] Redirect URLs are restricted.
[ ] Existing tests remain green.
[ ] New authentication tests pass.
[ ] Existing chat behavior is unchanged.
[ ] Existing agent behavior is unchanged.
[ ] Existing Zep behavior is unchanged.
[ ] Auth UI is isolated and minimal.
[ ] No unrelated refactor was introduced.
```

---

# 37. Final Architecture Contract

The implementation must preserve this relationship:

```text
USER
  │
  ▼
SUPABASE AUTH
  │
  │ authenticated user UUID
  ▼
IDENTITY MAPPER
  │
  │ supabase:<UUID>
  ├───────────────────────┐
  ▼                       ▼
ZEP USER              THREAD ID
  │                       │
  │ persistent memory     │ current conversation
  │                       │
  └─────────────┬─────────┘
                ▼
              AGENT
                ▼
               LLM
```

Email delivery must remain:

```text
SUPABASE AUTH
      │
      │ SMTP
      ▼
    RESEND
      │
      ▼
USER INBOX
      │
      │ click
      ▼
STREAMLIT CALLBACK
      │
      │ token_hash
      ▼
SUPABASE verify_otp()
      │
      ▼
AUTHENTICATED SESSION
```

This is the only new feature being implemented.

Everything else in the existing application should remain behaviorally unchanged.
