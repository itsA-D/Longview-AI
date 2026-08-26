"""Refresh-safe per-device storage tests (auth/persistent.py).

Simulated lifecycle: login -> cookie minted -> browser refresh (fresh
session state, same device id) -> session and UI state restored.
"""

import os
import time

import pytest

from auth.persistent import (
    DeviceAuthStorage,
    cleanup_stale_devices,
    new_device_id,
    valid_device_id,
)

UI_KEYS = ("messages", "user_context", "chat_initialized")


class TestRefreshSurvival:
    def test_session_restored_after_simulated_refresh(self, tmp_path):
        first = DeviceAuthStorage(
            {}, device_id=new_device_id(), device_dir=tmp_path, extra_keys=UI_KEYS
        )
        device = first.ensure_device()
        first.set_item("session", "access-token-1")
        first.set_item("refresh", "refresh-token-1")

        # Browser refresh: brand-new Streamlit state, same cookie.
        refreshed = DeviceAuthStorage(
            {}, device_id=device, device_dir=tmp_path, extra_keys=UI_KEYS
        )
        assert refreshed.get_item("session") == "access-token-1"
        assert refreshed.get_item("refresh") == "refresh-token-1"

    def test_ui_state_roundtrips_across_refresh(self, tmp_path):
        context = {"user_id": "supabase:u", "thread_id": "thread:t"}
        first = DeviceAuthStorage(
            {}, device_id=new_device_id(), device_dir=tmp_path, extra_keys=UI_KEYS
        )
        device = first.ensure_device()
        first._state["messages"] = [{"role": "user", "content": "hi"}]
        first._state["user_context"] = context
        first.set_item("session", "tok")  # triggers a save including extras

        restored = DeviceAuthStorage(
            {}, device_id=device, device_dir=tmp_path, extra_keys=UI_KEYS
        )
        assert restored._state["user_context"] == context
        assert restored._state["messages"] == [{"role": "user", "content": "hi"}]

    def test_writes_without_device_stay_in_memory_only(self, tmp_path):
        storage = DeviceAuthStorage({}, device_id=None, device_dir=tmp_path)
        storage.set_item("session", "pre-auth-token")

        assert list(tmp_path.iterdir()) == []
        assert storage.get_item("session") == "pre-auth-token"


class TestIsolation:
    def test_browsers_without_the_cookie_restore_nothing(self, tmp_path):
        owner = DeviceAuthStorage(
            {}, device_id=new_device_id(), device_dir=tmp_path
        )
        owner.ensure_device()
        owner.set_item("session", "owner-token")

        stranger = DeviceAuthStorage({}, device_id=None, device_dir=tmp_path)
        assert stranger.get_item("session") is None

    def test_different_devices_cannot_read_each_other(self, tmp_path):
        alice = DeviceAuthStorage(
            {}, device_id=new_device_id(), device_dir=tmp_path
        )
        alice.ensure_device()
        alice.set_item("session", "alice-token")

        bob = DeviceAuthStorage(
            {}, device_id=new_device_id(), device_dir=tmp_path
        )
        bob.ensure_device()
        assert bob.get_item("session") is None


class TestDeviceIdentity:
    @pytest.mark.parametrize(
        "bad",
        [
            None,
            "",
            "../../etc/passwd",
            "short-id",
            "../" + "a" * 40,
            "a" * 200,
            "has space_" + "a" * 30,
        ],
    )
    def test_invalid_device_ids_rejected(self, tmp_path, bad):
        storage = DeviceAuthStorage({}, device_id=bad, device_dir=tmp_path)
        assert storage.device_id is None

    def test_ensure_device_returns_valid_id_once(self, tmp_path):
        storage = DeviceAuthStorage({}, device_id=None, device_dir=tmp_path)
        first = storage.ensure_device()
        second = storage.ensure_device()
        assert valid_device_id(first)
        assert first == second


class TestWipe:
    def test_wipe_removes_file_and_memory(self, tmp_path):
        storage = DeviceAuthStorage(
            {}, device_id=new_device_id(), device_dir=tmp_path, extra_keys=UI_KEYS
        )
        device = storage.ensure_device()
        storage.set_item("session", "tok")
        storage._state["messages"] = ["m"]
        device_file = tmp_path / f"{device}.json"
        assert device_file.exists()

        storage.wipe_device()

        assert not device_file.exists()
        assert storage.get_item("session") is None
        assert "messages" not in storage._state
        assert storage.device_id is None

    def test_wipe_is_safe_without_device(self, tmp_path):
        storage = DeviceAuthStorage({}, device_id=None, device_dir=tmp_path)
        storage.wipe_device()  # must not raise


class TestHygiene:
    def test_cleanup_removes_only_stale_files(self, tmp_path):
        old = DeviceAuthStorage(
            {}, device_id=new_device_id(), device_dir=tmp_path
        )
        old.ensure_device()
        old.set_item("k", "v")
        aged_file = next(tmp_path.glob("*.json"))
        ancient = time.time() - 60 * 60 * 24 * 31
        os.utime(aged_file, (ancient, ancient))

        cleanup_stale_devices(tmp_path, ttl_seconds=30 * 24 * 60 * 60)

        assert not aged_file.exists()

    def test_cleanup_keeps_fresh_files_and_tolerates_missing_dir(self, tmp_path):
        fresh = DeviceAuthStorage(
            {}, device_id=new_device_id(), device_dir=tmp_path
        )
        fresh.ensure_device()
        fresh.set_item("k", "v")
        the_file = next(tmp_path.glob("*.json"))

        cleanup_stale_devices(tmp_path)
        cleanup_stale_devices(tmp_path / "does-not-exist")

        assert the_file.exists()


class TestRobustness:
    def test_corrupted_device_file_tolerated(self, tmp_path):
        device = new_device_id()
        (tmp_path / f"{device}.json").write_text("{not json", encoding="utf-8")

        storage = DeviceAuthStorage({}, device_id=device, device_dir=tmp_path)
        assert storage.get_item("anything") is None

    def test_overwrite_then_remove_persists_both(self, tmp_path):
        storage = DeviceAuthStorage(
            {}, device_id=new_device_id(), device_dir=tmp_path
        )
        device = storage.ensure_device()
        storage.set_item("k", "v1")
        storage.set_item("k", "v2")
        storage.remove_item("gone")

        reloaded = DeviceAuthStorage({}, device_id=device, device_dir=tmp_path)
        assert reloaded.get_item("k") == "v2"
        assert reloaded.get_item("gone") is None
