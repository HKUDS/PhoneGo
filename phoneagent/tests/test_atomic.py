"""Atomic file replacement must isolate writers and preserve committed state."""

from __future__ import annotations

import json
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Lock

import pytest

from phoneagent import atomic


def test_concurrent_writers_each_finish_with_a_complete_document(tmp_path, monkeypatch):
    path = tmp_path / "state.json"
    payloads = [{"writer": index, "text": str(index) * 100_000} for index in range(2)]
    ready = Barrier(2, timeout=5)
    replace = os.replace
    replacing = Lock()

    def replace_together(source, target):
        # Both files are closed before either writer can replace the target.
        ready.wait()
        with replacing:
            replace(source, target)

    monkeypatch.setattr(atomic.os, "replace", replace_together)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(atomic.write_json, str(path), data) for data in payloads]
        for future in futures:
            future.result(timeout=10)

    assert json.loads(path.read_text(encoding="utf-8")) in payloads
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize("operation", ["fsync", "replace"])
def test_failed_write_preserves_previous_file_and_removes_temp(tmp_path, monkeypatch, operation):
    path = tmp_path / "state.json"
    path.write_text('{"previous": true}', encoding="utf-8")

    def fail(*args):
        raise OSError("simulated I/O failure")

    monkeypatch.setattr(atomic.os, operation, fail)
    with pytest.raises(OSError, match="simulated I/O failure"):
        atomic.write_json(str(path), {"next": True})

    assert json.loads(path.read_text(encoding="utf-8")) == {"previous": True}
    assert list(tmp_path.iterdir()) == [path]


def test_write_failure_closes_and_removes_temp(tmp_path):
    path = tmp_path / "state.txt"
    path.write_text("previous", encoding="utf-8")
    with pytest.raises(UnicodeEncodeError):
        atomic.write_text(str(path), "\ud800")
    assert path.read_text(encoding="utf-8") == "previous"
    assert list(tmp_path.iterdir()) == [path]


def test_relative_path_round_trips_unicode_json(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    atomic.write_json("state.json", {"city": "杭州"})
    path = tmp_path / "state.json"
    assert "杭州" in path.read_text(encoding="utf-8")
    assert json.loads(path.read_text(encoding="utf-8")) == {"city": "杭州"}
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.skipif(os.name == "nt", reason="Windows does not expose POSIX permission bits")
@pytest.mark.parametrize("mode", [0o600, 0o640])
def test_replacement_has_requested_permissions(tmp_path, mode):
    path = tmp_path / "state.txt"
    atomic.write_text(str(path), "new", mode=mode)
    assert path.stat().st_mode & 0o777 == mode
