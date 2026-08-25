"""Memory isolation end-to-end scenario tests (spec §20/§21/§32).

The critical acceptance scenario, simulated against a stateful Zep fake
whose graphs are keyed strictly by the application user id:

    User A writes memory
        -> A logs out, logs back in
        -> memory still available

    User B runs the same query
        -> User A's memory is NOT returned
"""

import pytest

from auth.models import AuthenticatedUser
from memory.identity import get_app_user_id
from memory.threads import (
    UserContext,
    build_memory_context,
    build_thread_id,
    ensure_thread,
    ensure_zep_user,
    verify_thread_owner,
)


class StatefulZep:
    """Minimal stateful stand-in for zep_cloud.Zep.

    Graph facts and threads are stored PER app_user_id - mirroring the
    real server-side guarantee that identity scoping is enforced by the
    key under which data was written, never by client-supplied filters.
    """

    def __init__(self):
        self._facts = {}   # user_id -> {fact: rating}
        self._threads = {}  # thread_id -> owner user_id
        self.user = _Users(self)
        self.thread = _Threads(self)
        self.graph = _Graph(self)

    # -- graph ---------------------------------------------------------
    def add_fact(self, user_id, fact, rating=0.9):
        self._facts.setdefault(user_id, {})[fact] = rating

    def graph_search(self, *, user_id):
        """Only the authenticated user's own graph is ever visible."""
        return [
            type("Edge", (), {"fact": f, "score": r})
            for f, r in self._facts.get(user_id, {}).items()
        ]


class _Users:
    def __init__(self, store):
        self._store = store

    def get(self, user_id):
        if user_id not in self._store._facts and not any(
            t_owner == user_id for t_owner in self._store._threads.values()
        ):
            raise LookupError("User not found")
        return object()

    def add(self, **kwargs):
        self._store._facts.setdefault(kwargs["user_id"], {})


class _Graph:
    def __init__(self, store):
        self._store = store

    def search(self, *, query, user_id, scope=None, limit=None):
        edges = self._store.graph_search(user_id=user_id)
        return type("R", (), {"edges": edges[: limit or len(edges)]})


class _Threads:
    def __init__(self, store):
        self._store = store

    def create(self, thread_id, user_id):
        if thread_id in self._store._threads:
            raise RuntimeError("thread already exists")
        self._store._threads[thread_id] = user_id

    def get(self, thread_id):
        if thread_id not in self._store._threads:
            raise LookupError("Thread not found")
        return type("T", (), {"user_id": self._store._threads[thread_id]})

    def get_user_context(self, thread_id):
        return type("C", (), {"context": ""})


def _login(zep: StatefulZep, uuid: str, email: str) -> UserContext:
    """Simulate what app.ensure_memory_identity does after authentication."""
    user = AuthenticatedUser(id=uuid, email=email)
    app_user_id = get_app_user_id(user)  # canonical mapping, no exceptions
    ensure_zep_user(zep, app_user_id=app_user_id, email=email)
    thread_id = build_thread_id()
    ensure_thread(zep, user_id=app_user_id, thread_id=thread_id)
    return UserContext(user_id=app_user_id, thread_id=thread_id)


class TestCriticalIsolationScenario:
    def test_write_relogin_persists_and_other_user_blind(self):
        zep = StatefulZep()

        # --- User A, first login -------------------------------------
        ctx_a1 = _login(zep, "uuid-aaa", "alice@x.com")
        assert ctx_a1.user_id == "supabase:uuid-aaa"

        # Agent writes a fact into A's graph (as _zep_persist_user_message would).
        zep.add_fact(ctx_a1.user_id, "Alice is allergic to peanuts")

        # --- User A logs out, logs back in (new session/thread) ------
        ctx_a2 = _login(zep, "uuid-aaa", "alice@x.com")
        assert ctx_a2.user_id == ctx_a1.user_id  # stable identity
        assert ctx_a2.thread_id != ctx_a1.thread_id  # new conversation

        block_a = build_memory_context(
            zep, context=ctx_a2, query="what food allergies?"
        )
        assert "peanuts" in block_a  # memory survived re-login

        # --- User B logs in and asks the same question ---------------
        ctx_b = _login(zep, "uuid-bbb", "bob@x.com")
        assert ctx_b.user_id != ctx_a1.user_id

        block_b = build_memory_context(
            zep, context=ctx_b, query="what food allergies?"
        )
        assert "peanuts" not in block_b  # A's memory invisible to B

    def test_same_name_different_people_never_share_memory(self):
        zep = StatefulZep()
        # Two DIFFERENT supabase users who both call themselves "John Smith".
        ctx_1 = _login(zep, "uuid-john-one", "john.smith.one@x.com")
        ctx_2 = _login(zep, "uuid-john-two", "john.smith.two@x.com")

        zep.add_fact(ctx_1.user_id, "John One drives a red car")
        zep.add_fact(ctx_2.user_id, "John Two drives a blue car")

        block_1 = build_memory_context(zep, context=ctx_1, query="car?")
        block_2 = build_memory_context(zep, context=ctx_2, query="car?")
        assert "red car" in block_1 and "blue car" not in block_1
        assert "blue car" in block_2 and "red car" not in block_2


class TestCrossUserThreadAttack:
    def test_user_cannot_attach_to_another_users_thread(self):
        zep = StatefulZep()
        ctx_a = _login(zep, "uuid-aaa", "alice@x.com")
        ctx_b = _login(zep, "uuid-bbb", "bob@x.com")

        # B somehow obtains A's thread id and tries to use it.
        assert not verify_thread_owner(
            zep, thread_id=ctx_a.thread_id, expected_user_id=ctx_b.user_id
        )

    def test_lookup_failure_fails_closed(self):
        class BrokenThreads:
            def get(self, thread_id):
                raise RuntimeError("zep down")

        zep = StatefulZep()
        ctx_a = _login(zep, "uuid-aaa", "alice@x.com")
        zep.thread = BrokenThreads()
        assert not verify_thread_owner(
            zep, thread_id=ctx_a.thread_id, expected_user_id=ctx_a.user_id
        )


class TestIdentityCannotBeSpoofed:
    @pytest.mark.parametrize(
        "candidate",
        ["supabase:uuid-aaa", "uuid-aaa", "thread:whatever"],
        ids=["prefixed-id", "raw-uuid", "thread-as-user"],
    )
    def test_client_supplied_ids_do_not_map_into_identity(self, candidate):
        # Identity flows ONLY from AuthenticatedUser.id; there is no code
        # path accepting a client-provided string as an application id.
        from dataclasses import FrozenInstanceError

        user = AuthenticatedUser(id="uuid-bbb", email="bob@x.com")
        assert get_app_user_id(user) == "supabase:uuid-bbb"
        assert candidate != get_app_user_id(user)

        # And the model itself refuses mutation attempts.
        with pytest.raises(FrozenInstanceError):
            user.id = candidate
