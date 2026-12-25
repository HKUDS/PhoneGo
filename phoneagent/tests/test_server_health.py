"""GET /health: a content-free snapshot for preflight and diagnostics."""

from __future__ import annotations

import requests

from phoneagent import server


class _Device:
    display_id = 5

    def is_ready(self) -> bool:
        return True

    def display_alive(self) -> bool:
        return True


def test_health_reports_environment_without_user_content():
    config = server.ServerConfig(
        device_factory=lambda: _Device(),
        llm_factory=lambda: None,
        include_ui_text=True,
        map_paths=["a.yaml", "b.yaml"],
        token="secret-token",
    )
    httpd = server.start_server(0, config)
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        assert requests.get(base + "/health", timeout=5).status_code == 401
        body = requests.get(
            base + "/health", headers={"X-Agent-Token": "secret-token"}, timeout=5
        ).json()

        assert body["ok"] is True
        assert body["labels"] is True
        assert body["maps"] == 2
        assert body["device"] == {"ready": True, "alive": True, "display_id": 5}
        assert body["token_required"] is True
        # The app's diagnostics file may be shared; no task text belongs here.
        assert "answer" not in str(body)
        assert "question" not in str(body)
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_health_does_not_touch_the_display_while_a_task_is_cancelling():
    """A cancelling task still owns the single adb channel.

    Health must report "active" and must not call display_alive(): that is a
    shell command, and interleaving it with the agent's reads corrupts the
    stream.
    """
    class BusyDevice(_Device):
        def display_alive(self) -> bool:
            raise AssertionError("health touched adb while a task was active")

    config = server.ServerConfig(
        device_factory=lambda: BusyDevice(),
        llm_factory=lambda: None,
    )
    httpd = server.start_server(0, config)
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    tid = "health-cancelling"
    server.TASKS[tid] = {"state": "cancelling", "steps": [], "answer": "", "frame": ""}
    try:
        body = requests.get(base + "/health", timeout=5).json()
        assert body["active"] is True
        assert body["device"]["alive"] is None
    finally:
        server.TASKS.pop(tid, None)
        httpd.shutdown()
        httpd.server_close()
