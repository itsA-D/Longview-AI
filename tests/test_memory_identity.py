"""Memory identity, thread ownership, and retrieval isolation tests."""

import pytest

from auth.models import AuthenticatedUser
from memory.identity import get_app_user_id
from memory.threads import (
    DEFAULT_MIN_FACT_RATING,
    UserContext,
    build_memory_context,
    build_thread_id,
    ensure_thread,
    ensure_zep_user,
    retrieve_thread_context,
    retrieve_user_facts,
    verify_thread_owner,
)


class FakeEdge:
    def __init__(self, fact, score=0.9):
        self.fact = fact
        self.score = score


class FakeSearchResults:
    def __init__(self, edges):
        self.edges = edges


class FakeGraph:
    def __init__(self, results=None, error=None):
        self.results = results if results is not None else FakeSearchResults([])
        self.error = error
        self.calls = []

    def search(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.results


class FakeContextResponse:
    def __init__(self, context):
        self.context = context


class FakeThread:
    def __init__(self, context="", user_id=None, create_error=None):
        self._context = context
        self.user_id = user_id
        self.create_error = create_error
        self.created = []

    def get_user_context(self, thread_id=None, **kwargs):
        return FakeContextResponse(self._context)

    def create(self, *, thread_id, user_id, **kwargs):
        if self.create_error is not None:
            raise self.create_error
        self.created.append((thread_id, user_id))

    def get(self, thread_id=None, **kwargs):
        from types import SimpleNamespace

        return SimpleNamespace(user_id=self.user_id)


class FakeUsers:
    def __init__(self, existing=False, add_kwargs_supported=True):
        self.existing = existing
        self.added = []
        self.supports_fact_rating = add_kwargs_supported

    def get(self, user_id=None, **kwargs):
        if self.existing:
            return object()
        raise LookupError("User not found")

    def add(self, **kwargs):
        self.added.append(kwargs)
        return object()


class FakeZep:
    def __init__(self, graph=None, thread=None, users=None):
        self.graph = graph or FakeGraph()
        self.thread = thread or FakeThread()
        self.user = users or FakeUsers()


class TestUserIdentityIsolation:
    def test_users_are_isolated_by_authenticated_identity(self):
        alice = get_app_user_id(AuthenticatedUser("uuid-a", "alice@x.com"))
        bob = get_app_user_id(AuthenticatedUser("uuid-b", "bob@x.com"))
        assert alice != bob

    def test_same_human_across_sessions_keeps_identity(self):
        assert get_app_user_id(
            AuthenticatedUser("uuid-a", "alice@x.com")
        ) == get_app_user_id(AuthenticatedUser("uuid-a", "renamed@y.com"))


class TestThreadIdentities:
    def test_unique_and_prefixed(self):
        ids = {build_thread_id() for _ in range(50)}
        assert len(ids) == 50
        assert all(i.startswith("thread:") for i in ids)

    def test_thread_independent_of_user_identity(self):
        ctx = UserContext(user_id="supabase:u1", thread_id=build_thread_id())
        assert ctx.thread_id.startswith("thread:")
        assert ctx.user_id.startswith("supabase:")


class TestEnsureZepUser:
    def test_existing_user_not_recreated(self):
        users = FakeUsers(existing=True)
        zep = FakeZep(users=users)
        ensure_zep_user(zep, app_user_id="supabase:u1", email="a@x.com")
        assert users.added == []

    def test_missing_user_created_with_email(self):
        users = FakeUsers()
        zep = FakeZep(users=users)
        ensure_zep_user(zep, app_user_id="supabase:u1", email="a@x.com")
        assert users.added == [
            {"user_id": "supabase:u1", "email": "a@x.com"}
        ]

    def test_unsupported_kwargs_filtered_for_older_sdks(self):
        # SDK without fact_rating_instruction support: kwarg must be dropped
        users = FakeUsers(add_kwargs_supported=False)
        zep = FakeZep(users=users)

        from memory import threads as threads_module

        original = threads_module._filter_supported_kwargs

        def restricted(func, kwargs):
            allowed = {"user_id", "email"}
            return {k: v for k, v in kwargs.items() if k in allowed}

        threads_module._filter_supported_kwargs = restricted
        try:
            ensure_zep_user(
                zep,
                app_user_id="supabase:u1",
                email="a@x.com",
                fact_rating_instruction=object(),
            )
        finally:
            threads_module._filter_supported_kwargs = original

        assert "fact_rating_instruction" not in users.added[0]

    def test_already_exists_tolerated(self):
        class AlreadyExistsUsers(FakeUsers):
            def add(self, **kwargs):
                raise RuntimeError("user already exists with user_id")

        zep = FakeZep(users=AlreadyExistsUsers())
        ensure_zep_user(zep, app_user_id="supabase:u1")  # must not raise


class TestEnsureThread:
    def test_creates_bound_to_owner(self):
        thread = FakeThread()
        zep = FakeZep(thread=thread)
        ensure_thread(zep, user_id="supabase:u1", thread_id="thread:t1")
        assert thread.created == [("thread:t1", "supabase:u1")]

    def test_already_exists_tolerated(self):
        thread = FakeThread(create_error=RuntimeError("thread already exists"))
        zep = FakeZep(thread=thread)
        ensure_thread(zep, user_id="supabase:u1", thread_id="thread:t1")

    def test_unexpected_errors_propagate(self):
        thread = FakeThread(create_error=RuntimeError("network down"))
        zep = FakeZep(thread=thread)
        with pytest.raises(RuntimeError, match="network down"):
            ensure_thread(zep, user_id="supabase:u1", thread_id="thread:t1")


class TestThreadOwnership:
    def test_owner_match_allowed(self):
        zep = FakeZep(thread=FakeThread(user_id="supabase:u1"))
        assert verify_thread_owner(
            zep, thread_id="thread:t1", expected_user_id="supabase:u1"
        )

    def test_other_users_thread_denied(self):
        zep = FakeZep(thread=FakeThread(user_id="supabase:victim"))
        assert not verify_thread_owner(
            zep, thread_id="thread:t1", expected_user_id="supabase:attacker"
        )

    def test_lookup_failure_denies_by_default(self):
        class Broken:
            def get(self, thread_id=None, **kwargs):
                raise RuntimeError("boom")

        zep = FakeZep()
        zep.thread = Broken()
        assert not verify_thread_owner(
            zep, thread_id="thread:x", expected_user_id="supabase:u1"
        )


class TestRetrieveUserFacts:
    def test_search_scoped_to_authenticated_user(self):
        graph = FakeGraph(results=FakeSearchResults([FakeEdge("fact", 0.9)]))
        zep = FakeZep(graph=graph)
        retrieve_user_facts(zep, app_user_id="supabase:me", query="q")
        assert graph.calls[0]["user_id"] == "supabase:me"
        assert graph.calls[0]["scope"] == "edges"

    def test_relevance_threshold_filters_low_value_facts(self):
        edges = [FakeEdge("core preference", 0.92), FakeEdge("weather chatter", 0.4)]
        zep = FakeZep(graph=FakeGraph(results=FakeSearchResults(edges)))
        facts = retrieve_user_facts(
            zep, app_user_id="u", query="q", min_fact_rating=0.7
        )
        assert "core preference" in facts
        assert "weather chatter" not in facts

    def test_deduplicates_and_caps_limit(self):
        edges = [FakeEdge(f"f{i}", 0.9) for i in range(10)] + [FakeEdge("f0", 0.9)]
        zep = FakeZep(graph=FakeGraph(results=FakeSearchResults(edges)))
        facts = retrieve_user_facts(zep, app_user_id="u", query="q", limit=3)
        lines = facts.splitlines()
        assert len(lines) == 3

    def test_no_edges_returns_none(self):
        zep = FakeZep(graph=FakeGraph(results=FakeSearchResults([])))
        assert retrieve_user_facts(zep, app_user_id="u", query="q") is None

    def test_missing_graph_returns_none_not_crash(self):
        zep = FakeZep(graph=FakeGraph(error=LookupError("graph not found")))
        assert retrieve_user_facts(zep, app_user_id="u", query="q") is None

    def test_provider_errors_propagate(self):
        zep = FakeZep(graph=FakeGraph(error=RuntimeError("500 boom")))
        with pytest.raises(RuntimeError):
            retrieve_user_facts(zep, app_user_id="u", query="q")


class TestRetrieveThreadContext:
    def test_strips_whitespace(self):
        zep = FakeZep(thread=FakeThread(context="  notes here \n"))
        assert retrieve_thread_context(zep, thread_id="t") == "notes here"

    def test_blank_returns_none(self):
        zep = FakeZep(thread=FakeThread(context="   "))
        assert retrieve_thread_context(zep, thread_id="t") is None


class TestBuildMemoryContext:
    def _zep(self, edges, thread_context):
        return FakeZep(
            graph=FakeGraph(results=FakeSearchResults(edges)),
            thread=FakeThread(context=thread_context),
        )

    def test_combines_user_and_thread_sections(self):
        zep = self._zep([FakeEdge("likes blue", 0.9)], "talked about colors")
        ctx = UserContext(user_id="supabase:u", thread_id="thread:t")
        block = build_memory_context(zep, context=ctx, query="color?")
        assert "Long-term facts about the user:" in block
        assert "- likes blue" in block
        assert "Current conversation notes:" in block
        assert "talked about colors" in block

    def test_empty_memory_falls_back_to_safe_placeholder(self):
        zep = self._zep([], "")
        ctx = UserContext(user_id="supabase:u", thread_id="thread:t")
        assert (
            build_memory_context(zep, context=ctx, query="?")
            == "No specific facts recalled."
        )

    def test_default_threshold_matches_configured_default(self):
        assert DEFAULT_MIN_FACT_RATING == 0.7
