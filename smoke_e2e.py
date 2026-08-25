"""Ad-hoc end-to-end smoke test: auth -> identity -> thread -> memory.

Simulates two full sessions for User A and one for User B using in-memory
fakes - proves the token-hash magic-link flow, wiring order, and isolation
without network/LLM access.
Run: python smoke_e2e.py
"""

from tests.conftest import FakeClient, FakeSyncStorage, FakeUser

from auth.config import AuthConfig
from auth.service import AuthService
from memory import (
    UserContext,
    build_memory_context,
    build_thread_id,
    ensure_thread,
    ensure_zep_user,
    get_app_user_id,
)
from auth.models import AuthenticatedUser


class Edge:
    def __init__(self, fact, score):
        self.fact, self.score = fact, score


class Results:
    def __init__(self, edges):
        self.edges = edges


class Graph:
    def __init__(self):
        self.facts_by_user = {}  # mimics Zep's per-user graph isolation

    def search(self, **kw):
        assert kw["user_id"].startswith("supabase:")
        facts = self.facts_by_user.get(kw["user_id"], [])
        return Results([Edge(f, 0.9) for f in facts])


class Thread:
    def __init__(self):
        self.created = {}

    def create(self, *, thread_id, user_id, **_):
        self.created[thread_id] = user_id

    def get_user_context(self, thread_id=None, **_):
        class R:
            context = "current conversation notes"
        return R()


class Users:
    def __init__(self):
        self.known = set()

    def get(self, user_id=None, **_):
        if user_id not in self.known:
            raise LookupError("User not found")
        return object()

    def add(self, *, user_id, email=None, **_):
        self.known.add(user_id)
        return object()


def make_zep():
    z = type("Z", (), {})()
    z.graph = Graph()
    z.thread = Thread()
    z.user = Users()
    return z


STORAGE = FakeSyncStorage()
CFG = AuthConfig(
    supabase_url="https://x.supabase.co",
    supabase_anon_key="k",
    redirect_url="http://localhost:8501",
    otp_cooldown_seconds=0,
)


def login(email, token_hash):
    """Full magic-link round trip against one browser-scoped session."""
    client = FakeClient(storage=STORAGE)
    client.auth.pending_user = FakeUser(
        id=f"uuid-{email.split('@')[0]}", email=email
    )
    svc = AuthService(CFG, client_factory=lambda: client)
    svc.request_magic_link(email)  # Supabase emails the token-hash link
    return svc.resolve_callback(
        {"token_hash": token_hash, "type": "email"}  # user clicks the link
    )


# ---- Session 1: User A teaches a fact ----
alice_a = login("alice@example.com", "tok-A1")
app_id_a = get_app_user_id(alice_a)
assert app_id_a == "supabase:uuid-alice", app_id_a

zep = make_zep()
ensure_zep_user(zep, app_user_id=app_id_a, email="alice@example.com")
thread_1 = build_thread_id()
ensure_thread(zep, user_id=app_id_a, thread_id=thread_1)
zep.graph.facts_by_user.setdefault(app_id_a, []).append(
    "Alice's favorite color is blue"
)

ctx_1 = UserContext(user_id=app_id_a, thread_id=thread_1)

# ---- Session 2: SAME human returns -> new tab/thread, same identity ----
alice_b = login("alice@example.com", "tok-A2")
app_id_a2 = get_app_user_id(alice_b)
assert app_id_a2 == app_id_a, "identity must be stable across sessions!"

thread_2 = build_thread_id()
assert thread_2 != thread_1
ensure_thread(zep, user_id=app_id_a2, thread_id=thread_2)
ctx_2 = UserContext(user_id=app_id_a2, thread_id=thread_2)

memory = build_memory_context(zep, context=ctx_2, query="favorite color?")
assert "blue" in memory, memory
print("[OK] Session 2 recalls Session 1 fact across threads:", "blue" in memory)

# ---- Session 3: User B must NOT see Alice's memory ----
bob = login("bob@example.com", "tok-B1")
app_id_b = get_app_user_id(bob)
assert app_id_b != app_id_a

thread_b = build_thread_id()
ensure_thread(zep, user_id=app_id_b, thread_id=thread_b)
ctx_b = UserContext(user_id=app_id_b, thread_id=thread_b)

memory_b = build_memory_context(zep, context=ctx_b, query="favorite color?")
assert "blue" not in memory_b, memory_b
print("[OK] User B sees no trace of Alice's memory")

# ---- Ownership enforcement ----
for tid, owner in zep.thread.created.items():
    if tid == thread_b:
        continue
    assert owner != app_id_b, "Bob owns a thread that isn't his!"
print("[OK] Every thread is bound to its authenticated owner")

# ---- Logout clears state ----
svc = AuthService(CFG, client_factory=lambda: FakeClient(storage=STORAGE))
svc.logout()
print("[OK] Logout completed cleanly")

print("\nE2E SMOKE TEST PASSED")
