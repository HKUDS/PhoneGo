"""Write a file so that a crash cannot leave half of it behind.

The app is force-stopped a lot (every install during development, and every
OEM battery manager in production), and these files hold state that is not
recoverable from anywhere else: the pins that decide which map is in use, the
risk marks that stop the agent from tapping a captcha, the user's memories.
A plain ``open(path, "w")`` truncates first, so being killed mid-write loses the
whole file rather than the last change.

``os.replace`` is atomic on the same filesystem, which is why the temporary
file is written beside the target and not in /tmp.
"""
from __future__ import annotations

import json
import os
import tempfile


def write_text(path: str, text: str, mode: int = 0o600) -> None:
    """Replace a file with one complete write; concurrent writers are last-wins."""
    # Each writer owns its staging file. Sharing path.tmp lets another writer
    # truncate it or rename it away before this write reaches os.replace.
    handle = tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", delete=False,
        dir=os.path.dirname(path) or ".",
        prefix=f".{os.path.basename(path)}.", suffix=".tmp",
    )
    tmp = handle.name
    try:
        with handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.chmod(tmp, mode)
        except OSError:
            pass
        os.replace(tmp, path)
    finally:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass


def write_json(path: str, data, indent: int = 1, mode: int = 0o600) -> None:
    write_text(path, json.dumps(data, ensure_ascii=False, indent=indent), mode)
