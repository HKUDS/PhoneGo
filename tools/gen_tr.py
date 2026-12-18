#!/usr/bin/env python3
"""Regenerate the Chinese→English map in Tr.java from tools/tr_table.py.

The table is the source of truth; Tr.java is the generated copy that ships in
the app. Run this after editing the table:

    python3 tools/gen_tr.py

Only the `static { put(...); }` block is replaced; the rest of Tr.java (the
lookup, the view walker) is left exactly as it is.
"""
from __future__ import annotations

import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from tr_table import T  # noqa: E402

TARGET = HERE.parent / "android-app/app/src/main/java/com/phoneagent/app/Tr.java"
START = "    static {\n"
END = "\n    }\n\n    /** Translate every TextView"


def java_string(value: str) -> str:
    """Escape a Java string literal, keeping non-ASCII readable in the file."""
    out = []
    for ch in value:
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\t":
            out.append("\\t")
        elif ord(ch) < 0x20 or ord(ch) in (0x2028, 0x2029):
            out.append("\\u%04x" % ord(ch))
        else:
            out.append(ch)
    return "".join(out)


def main() -> int:
    src = TARGET.read_text(encoding="utf-8")
    start = src.index(START) + len(START)
    end = src.index(END, start)
    lines = [
        f'        put("{java_string(zh)}", "{java_string(en)}");'
        for zh, en in T.items()
    ]
    TARGET.write_text(src[:start] + "\n".join(lines) + src[end:], encoding="utf-8")
    print(f"{len(T)} entries written to {TARGET.relative_to(HERE.parent)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
