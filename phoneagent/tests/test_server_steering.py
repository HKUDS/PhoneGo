"""POST /task/<id>/steer: additions for a task that is still running."""

from __future__ import annotations

import requests

from phoneagent import server


def _post(base: str, path: str, payload: dict) -> requests.Response:
    return requests.post(
        base + path,
        json=payload,
        headers={"X-Agent-Token": "steer-token"},
        timeout=5,
    )


def test_a_steering_message_is_queued_then_delivered():
    config = server.ServerConfig(
        device_factory=lambda: None,
        llm_factory=lambda: None,
        token="steer-token",
    )
    httpd = server.start_server(0, config)
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    tid = "steer-running"
    server.TASKS[tid] = {
        "state": "running", "steps": [], "answer": "", "frame": "",
        "steer_received": 0, "steer_applied": 0,
    }
    try:
        response = _post(base, f"/task/{tid}/steer", {"text": "改点右下角"})

        assert response.status_code == 200
        assert response.json() == {"ok": True, "queued": 1}
        assert server.STEERING[tid] == ["改点右下角"]
        assert server.TASKS[tid]["steer_received"] == 1
        assert server.TASKS[tid]["steer_applied"] == 0

        assert server._take_steering(tid) == ["改点右下角"]
        assert server.TASKS[tid]["steer_applied"] == 1
        assert tid not in server.STEERING
    finally:
        server.TASKS.pop(tid, None)
        server.STEERING.pop(tid, None)
        httpd.shutdown()
        httpd.server_close()


def test_steering_is_refused_when_there_is_nowhere_to_put_it():
    config = server.ServerConfig(
        device_factory=lambda: None,
        llm_factory=lambda: None,
        token="steer-token",
    )
    httpd = server.start_server(0, config)
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    tid = "steer-waiting"
    server.TASKS[tid] = {"state": "waiting", "steps": [], "answer": "", "frame": ""}
    try:
        response = _post(base, f"/task/{tid}/steer", {"text": "顺便看一下价格"})
        assert response.status_code == 409
        assert response.json()["error"] == "task_waiting"
        assert response.status_code == 409
        assert tid not in server.STEERING

        server.TASKS[tid]["state"] = "done"
        response = _post(base, f"/task/{tid}/steer", {"text": "顺便看一下价格"})
        assert response.status_code == 409
        assert response.json()["error"] == "task_finished"

        server.TASKS[tid]["state"] = "running"
        response = _post(base, f"/task/{tid}/steer", {"text": "  "})
        assert response.status_code == 400
    finally:
        server.TASKS.pop(tid, None)
        server.STEERING.pop(tid, None)
        httpd.shutdown()
        httpd.server_close()
