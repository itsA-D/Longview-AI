"""Conversation (thread) identity and memory retrieval.

Identity model:
    - user identity  -> stable, derived from authentication (identity.py)
    - thread identity -> one per conversation: "thread:<uuid>"
    - a user owns many threads; long-term facts live at the user level

Retrieval:
    - retrieve_user_facts(): semantic search scoped to the authenticated
      user's whole graph (cross-conversation long-term memory)
    - retrieve_thread_context(): context for the active conversation only
"""

import inspect
import uuid
from dataclasses import dataclass

THREAD_ID_PREFIX = "thread:"
DEFAULT_MIN_FACT_RATING = 0.7


@dataclass(frozen=True)
class UserContext:
    """Explicit dependency bundle passed to components needing identity."""

    user_id: str
    thread_id: str


def build_thread_id() -> str:
    return f"{THREAD_ID_PREFIX}{uuid.uuid4()}"


# ----------------------------------------------------------------------
# Zep user / thread lifecycle
# ----------------------------------------------------------------------


def ensure_zep_user(
    zep_client,
    *,
    app_user_id: str,
    email: str | None = None,
    fact_rating_instruction=None,
) -> None:
    """Get-or-create the Zep user backing the authenticated application user."""
    try:
        zep_client.user.get(user_id=app_user_id)
        return
    except Exception as exc:
        # Fail closed on provider failures. Only an unambiguous missing-user
        # response may result in a create attempt.
        if not _is_not_found(exc):
            raise

    kwargs = {"user_id": app_user_id}
    if email:
        kwargs["email"] = email
    if fact_rating_instruction is not None:
        kwargs["fact_rating_instruction"] = fact_rating_instruction

    supported = _filter_supported_kwargs(zep_client.user.add, kwargs)
    try:
        zep_client.user.add(**supported)
    except Exception as exc:
        if "already exists" in str(exc).lower():
            return
        raise


def ensure_thread(zep_client, *, user_id: str, thread_id: str) -> None:
    """Create the conversation thread bound to its owner (idempotent).

    Threads are always created server-side with the authenticated user's
    id; clients can never supply an arbitrary owner.
    """
    try:
        zep_client.thread.create(thread_id=thread_id, user_id=user_id)
    except Exception as exc:
        if "already exists" not in str(exc).lower():
            raise


def verify_thread_owner(zep_client, *, thread_id: str, expected_user_id: str) -> bool:
    """Verify that a thread belongs to the given application user.

    Used whenever a persisted thread id is reattached to a session.
    """
    try:
        thread = zep_client.thread.get(thread_id=thread_id)
    except Exception:
        return False
    owner = getattr(thread, "user_id", None)
    return bool(owner) and owner == expected_user_id


# ----------------------------------------------------------------------
# Memory retrieval
# ----------------------------------------------------------------------


def retrieve_user_facts(
    zep_client,
    *,
    app_user_id: str,
    query: str,
    min_fact_rating: float = DEFAULT_MIN_FACT_RATING,
    limit: int = 12,
) -> str | None:
    """Relevance-filtered semantic facts for this user across ALL threads."""
    try:
        results = zep_client.graph.search(
            query=query,
            user_id=app_user_id,
            scope="edges",
            limit=max(limit * 3, limit),
        )
    except Exception as exc:
        if _is_not_found(exc):
            return None
        raise

    edges = getattr(results, "edges", None) or []
    facts: list[str] = []
    seen: set[str] = set()
    for edge in edges:
        fact = (getattr(edge, "fact", "") or "").strip()
        if not fact or fact in seen:
            continue
        score = _edge_score(edge)
        if score is not None and score < min_fact_rating:
            continue
        seen.add(fact)
        facts.append(fact)
        if len(facts) >= limit:
            break

    if not facts:
        return None
    return "\n".join(f"- {fact}" for fact in facts)


def retrieve_thread_context(zep_client, *, thread_id: str) -> str | None:
    """Conversation-scoped context for the active thread."""
    try:
        response = zep_client.thread.get_user_context(thread_id=thread_id)
    except Exception as exc:
        if _is_not_found(exc):
            return None
        raise
    context = getattr(response, "context", None)
    return context.strip() or None if isinstance(context, str) else None


def build_memory_context(
    zep_client,
    *,
    context: UserContext,
    query: str,
    min_fact_rating: float = DEFAULT_MIN_FACT_RATING,
) -> str:
    """Combined user-level + thread-level memory block for the system prompt."""
    sections: list[str] = []

    user_facts = retrieve_user_facts(
        zep_client,
        app_user_id=context.user_id,
        query=query,
        min_fact_rating=min_fact_rating,
    )
    if user_facts:
        sections.append(f"Long-term facts about the user:\n{user_facts}")

    thread_context = retrieve_thread_context(zep_client, thread_id=context.thread_id)
    if thread_context:
        sections.append(f"Current conversation notes:\n{thread_context}")

    if not sections:
        return "No specific facts recalled."
    return "\n\n".join(sections)


# ----------------------------------------------------------------------
# helpers
# ----------------------------------------------------------------------


def _edge_score(edge) -> float | None:
    for attr in ("score", "relevance"):
        value = getattr(edge, attr, None)
        if isinstance(value, (int, float)):
            return float(value)
    return None


def _is_not_found(exc: Exception) -> bool:
    status = getattr(exc, "status_code", None) or getattr(exc, "status", None)
    if status == 404:
        return True
    type_name = type(exc).__name__.lower()
    if "notfound" in type_name:
        return True
    # Last resort across SDK versions whose error types vary.
    return "not found" in str(exc).lower()


def _filter_supported_kwargs(func, kwargs: dict) -> dict:
    try:
        params = inspect.signature(func).parameters
    except (TypeError, ValueError):
        return kwargs
    if any(param.kind is inspect.Parameter.VAR_KEYWORD for param in params.values()):
        return kwargs
    return {k: v for k, v in kwargs.items() if k in params}
