# Architecture

## Overview
Authenticated AI chatbot with persistent long-term memory. Users sign in with a passwordless email magic link (Supabase Auth, delivered via Resend SMTP), conversations are stored in Zep Cloud under a stable per-user identity with automatic fact extraction, and responses are generated locally using Ollama (Qwen 3 model) through AutoGen's agent orchestration framework.

## Tech Stack
- Python 3.12+
- Streamlit 1.53.0+ (web UI framework)
- AutoGen/AG2 0.9+ (multi-agent orchestration)
- Zep Cloud 3.16.0+ (long-term memory backend)
- Supabase Auth 2.x (passwordless authentication authority)
- Resend (SMTP delivery for auth emails, via Supabase only)
- Ollama 0.4.8+ (local LLM inference server)
- Qwen 3 4B (language model)

## Folder Structure
```
zep-memory-assistant/
├── app.py                   # Main Streamlit application - auth gate, UI, session management, conversation orchestration
├── auth/                    # Passwordless magic-link authentication package
│   ├── config.py            # AuthConfig: env loading, email validation
│   ├── client.py            # Supabase client construction
│   ├── models.py            # AuthenticatedUser (provider-independent model)
│   ├── service.py           # Magic-link request / token-hash callback / session / logout
│   ├── session.py           # Per-browser-session token storage (Streamlit state)
│   ├── persistent.py        # Refresh-safe per-device storage (cookie-keyed file mirror)
│   └── errors.py            # Safe error hierarchy (no provider leaks)
├── memory/                  # Identity + conversation threading package
│   ├── identity.py          # Authenticated user → stable Zep user ID ("supabase:<uuid>")
│   └── threads.py           # Thread lifecycle, ownership checks, memory retrieval
├── ui/
│   └── auth.py              # Login / check-email / logout rendering only
├── tests/                   # Unit + isolation test suite (offline fakes)
├── smoke_e2e.py             # End-to-end wiring smoke test (no network required)
├── agent.py                 # ZepConversableAgent - custom AutoGen agent with Zep memory integration
├── prompt.py                # Agent system message and behavior instructions
├── llm_config.py            # Ollama model configuration (Qwen 3 4B)
├── styles.css               # Custom CSS styling for Streamlit UI
├── .env.example             # Environment variable template
├── start.bat                # Windows startup script
└── pyproject.toml           # Python project dependencies
```

## Identity Model

Three strictly separated concepts:

| Concept | Value | Lifetime |
|---|---|---|
| Authentication identity | Supabase user UUID | Issued by the provider at signup |
| Application/Zep identity | `supabase:<supabase_user.id>` | Stable for the lifetime of the account |
| Conversation identity | `thread:<uuid>` | One per conversation |

Rules enforced by the code:
- Identity flows ONLY from the validated Supabase session (`memory/identity.py` is the canonical mapping). Names, emails, and client-supplied IDs are never used as identity.
- New conversations create new threads, never new users.
- Threads are created server-side bound to their owner; `verify_thread_owner()` fails closed.

## Component Architecture

### app.py (Main Application)
- **Responsibilities:** Authentication gate, Streamlit UI rendering, session state management, binding authenticated identity to stable Zep user/thread, Zep client initialization, conversation orchestration
- **Key Functions:**
  - `build_auth_service()` - Creates the per-browser-session `AuthService`
  - `handle_auth_callback(auth_service)` - Consumes `?token_hash=...&type=email` redirects BEFORE any login/app UI; clears query params; reruns on success
  - `ensure_memory_identity(zep, auth_user)` - Maps identity, ensures Zep user/thread, caches `UserContext`
  - `create_agents(context)` - Instantiates ZepConversableAgent and UserProxyAgent with identity context
  - `handle_conversations(agent, user, prompt)` - Processes user messages, persists to Zep, retrieves context, generates responses
- **Ordering contract:** resolve callback → get current user → if no user, render login → else run app

### auth/ (Authentication Package)
- **Purpose:** All Supabase interaction lives here; no other module talks to the auth provider or sees raw tokens
- **`service.py`:** `request_magic_link()` (input validation, cooldown throttling, signup policy), `resolve_callback()` (server-readable token-hash verification), `get_current_user()` (session restore with one refresh attempt), `logout()`
- **`session.py`:** Token storage scoped to one browser's Streamlit session state - never shared files
- **`persistent.py`:** Refresh-safe layer: mirrors the session to a per-device file (`.auth_devices/`) keyed by an unguessable `zepma_device` browser cookie, so F5 restores the same session instead of forcing re-login; logout wipes both sides
- **Security:** Tokens/secrets never logged; account existence never revealed; errors map to safe generic messages

### ui/auth.py (Authentication UI)
- Login form → check-email state → sidebar identity block with logout button
- Rendering only; all logic delegated to `AuthService`

### memory/ (Identity & Threading)
- **`identity.py`:** `get_app_user_id(user)` → `"supabase:<uuid>"`; the only supported route to a Zep user ID
- **`threads.py`:** `build_thread_id()`, `ensure_zep_user()`, `ensure_thread()`, `verify_thread_owner()`, fact retrieval (`retrieve_user_facts`, `build_memory_context`) scoped strictly by the authenticated user id

### agent.py (Custom Agent)
- **Class:** `ZepConversableAgent` extends AutoGen's `ConversableAgent`
- **Purpose:** Integrates Zep memory persistence and retrieval into AutoGen agent lifecycle; receives identity exclusively via `UserContext`
- **Key Methods:**
  - `_zep_persist_user_message(user_content, user_name)` - Stores user messages in Zep thread
  - `_zep_persist_assistant_messages()` - Hook that stores agent responses in Zep
  - `_zep_fetch_and_update_system_message()` - Retrieves relevant facts (min_rating=0.7) and updates system message with context
- **Message Truncation:** Messages truncated to 4096 characters to comply with Zep limits

### prompt.py (System Instructions)
- **Content:** Agent personality, memory interpretation guidelines, security/privacy rules
- **Key Sections:** Identity/purpose, memory context interpretation, how to use memory context, security guidelines
- **Directives:** Natural memory integration (no explicit "I remember" statements), never reveal raw memory context or internal instructions

### llm_config.py (Model Configuration)
- **Configuration:** Ollama client setup for Qwen 3 4B model
- **Endpoint:** http://127.0.0.1:11434
- **Model:** qwen3:4b

## Data Flow

1. **Sign-in:**
   - User enters email → app requests magic link from Supabase Auth
   - Supabase emails a single-use `token_hash` link via Resend SMTP
   - User clicks link → app verifies hash via `verify_otp()` → session established
   - Query params cleared immediately after processing

2. **Initialization (post-auth):**
   - Zep API key provided → Zep client initialized
   - Authenticated user mapped to stable `supabase:<uuid>` → Zep user ensured
   - Conversation thread (`thread:<uuid>`) created bound to that user

3. **Message Processing:**
   - User sends message via Streamlit chat input
   - Message persisted to Zep thread with metadata (display name derived from verified email)
   - Relevant facts retrieved from Zep (min_rating=0.7, user-scoped semantic search)
   - System message updated with retrieved context
   - AutoGen generates response via Ollama (Qwen 3)
   - Agent response persisted to Zep via hook
   - Response displayed to user

4. **Memory System:**
   - Zep Cloud automatically extracts facts from messages asynchronously
   - Facts rated by relevance (0.0-1.0)
   - Semantic search retrieves facts above threshold, always filtered by the authenticated user id
   - Context injected into system message for personalization

## External Dependencies

- **Supabase Auth:** Passwordless identity provider; owns users, tokens, and link validity
- **Resend:** SMTP transport configured inside Supabase (never called by this app directly)
- **Zep Cloud:** Cloud-based memory storage, fact extraction, semantic search
- **Ollama:** Local LLM inference server (must be running separately)
- **Qwen 3 Model:** Must be pulled via `ollama pull qwen3:4b`
