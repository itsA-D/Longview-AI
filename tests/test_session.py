"""Per-browser session storage tests."""

from auth.session import SessionAuthStorage


class TestSessionAuthStorage:
    def test_set_get_and_remove_are_namespaced(self):
        state = {"ui_state": "kept"}
        storage = SessionAuthStorage(state)

        assert storage.get_item("missing") is None
        storage.set_item("token", "value")
        assert storage.get_item("token") == "value"
        assert state["ui_state"] == "kept"
        assert "token" not in state

        storage.remove_item("token")
        assert storage.get_item("token") is None

    def test_separate_browser_states_are_isolated(self):
        browser_a = SessionAuthStorage({})
        browser_b = SessionAuthStorage({})
        browser_a.set_item("session", "user-a-token")

        assert browser_b.get_item("session") is None

    def test_instances_for_the_same_browser_share_state(self):
        browser_state = {}
        SessionAuthStorage(browser_state).set_item("session", "user-a-token")

        assert SessionAuthStorage(browser_state).get_item("session") == "user-a-token"
