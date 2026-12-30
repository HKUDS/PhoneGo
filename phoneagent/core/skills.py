"""Skills learned from a successful task.

A skill is not another app map.  The map is the compiled navigation graph of
one app; a skill is a short, user-approved sequence of concrete UI actions
(plus optional map operations) that was observed to finish a task once.  It is
stored separately, never edits a map, and falls back to the normal agent as
soon as a target or a screen check no longer matches.

The file format is deliberately small and JSON-backed:

    {
      "id": "...", "title": "...", "status": "trial",
      "apps": ["..."], "inputs": [{"name", "label", "required"}],
      "steps": [{"action": "tap_text", "text": "搜索"}, ...],
      "trial": {"success": 0, "failure": 0, ...}
    }

Inputs are `{{name}}` placeholders in string values.  Every screen check is
an ``expect`` step, so the replay can stop before touching a screen it was
not recorded on.  The first version only accepts a trace from one app and
does not support shell or web actions.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Tuple

from ..atomic import write_json
from .memory import is_sensitive


SKILL_SCHEMA = 1
TRACE_SCHEMA = 1
TRACE_TTL_SECONDS = 7 * 24 * 3600
STATUSES = ("trial", "active", "disabled")

#: The actions a learned skill may contain.  `finish` and `expect` are managed
#: by the compiler/runtime; shell and web tools are deliberately excluded from
#: the first version because they change the risk profile completely.
SKILL_ACTIONS = frozenset(
    {
        "launch",
        "map_op",
        "tap_text",
        "tap",
        "long_press",
        "swipe",
        "type",
        "scroll",
        "key",
        "back",
        "home",
        "wait",
        "expect",
        "finish",
    }
)

_INPUT_RE = re.compile(r"^[a-z_][a-z0-9_]{0,31}$")
_PLACEHOLDER_RE = re.compile(r"\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\}\}")
_SKILL_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_TASK_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_PACKAGE_RE = re.compile(r"^[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)*$")
_APP_PACKAGE_RE = re.compile(r"^[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)+$")

_CHROME_PACKAGES = {
    "android",
    "com.android.systemui",
    "com.phoneagent.app",
    "com.miui.home",
    "com.android.launcher",
    "com.android.launcher3",
    "com.baidu.input_mi",
    "com.iflytek.inputmethod.miui",
    "com.sohu.inputmethod.sogou.xiaomi",
    "com.google.android.inputmethod.latin",
    "com.android.inputmethod.latin",
    "com.samsung.android.honeyboard",
    "com.touchtype.swiftkey",
}

_UNSAFE_ACTIONS = {
    "shell",
    "web_open",
    "web_text",
    "web_click",
    "web_type",
    "web_network",
    "web_scroll",
    "ask_user",
    "hand_over",
    "need_verification",
    "note",
    "notes",
}

#: The server builds a fresh SkillStore for every request, so a lock attached to
#: an instance would not protect anything.  One process owns the skills
#: directory; a shared re-entrant lock serialises trial, status and delete
#: updates across those instances.
_STORE_LOCK = threading.RLock()


class SkillError(ValueError):
    """The skill or its trace cannot be turned into a safe executable skill."""


def default_trial() -> Dict[str, Any]:
    return {
        "success": 0,
        "failure": 0,
        "consecutive_success": 0,
        "consecutive_failure": 0,
        "last_ok": None,
        "last_task": "",
        "last_at": 0.0,
    }


def _strings(value: Any) -> Iterable[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _strings(item)


def _finite_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _placeholder_names(value: Any) -> set:
    names = set()
    for text in _strings(value):
        names.update(_PLACEHOLDER_RE.findall(text))
    return names


@dataclass
class Skill:
    id: str = ""
    title: str = ""
    steps: List[dict] = field(default_factory=list)
    status: str = "trial"
    description: str = ""
    inputs: List[dict] = field(default_factory=list)
    apps: List[str] = field(default_factory=list)
    source: Dict[str, Any] = field(default_factory=dict)
    trial: Dict[str, Any] = field(default_factory=default_trial)
    version: int = 1
    created_at: float = 0.0
    updated_at: float = 0.0
    display: str = ""
    fallback: str = "agent"

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Skill":
        if not isinstance(data, dict):
            raise SkillError("skill must be an object")
        trial = default_trial()
        trial.update(data.get("trial") or {})
        return cls(
            id=str(data.get("id") or ""),
            title=str(data.get("title") or ""),
            steps=list(data.get("steps") or []),
            status=str(data.get("status") or "trial"),
            description=str(data.get("description") or ""),
            inputs=list(data.get("inputs") or []),
            apps=[str(a) for a in (data.get("apps") or [])],
            source=dict(data.get("source") or {}),
            trial=trial,
            version=int(data.get("version") or 1),
            created_at=float(data.get("created_at") or 0),
            updated_at=float(data.get("updated_at") or 0),
            display=str(data.get("display") or ""),
            fallback=str(data.get("fallback") or "agent"),
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": SKILL_SCHEMA,
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "status": self.status,
            "apps": list(self.apps),
            "inputs": [dict(item) for item in self.inputs],
            "steps": [dict(item) for item in self.steps],
            "source": dict(self.source),
            "trial": dict(self.trial),
            "version": self.version,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "display": self.display,
            "fallback": self.fallback,
        }

    def validate(self) -> List[str]:
        problems: List[str] = []
        if self.id and not _SKILL_ID_RE.match(self.id):
            problems.append("invalid id")
        if not self.title.strip():
            problems.append("title is empty")
        if len(self.title) > 120:
            problems.append("title is too long")
        if self.status not in STATUSES:
            problems.append(f"invalid status {self.status!r}")
        if not isinstance(self.steps, list) or not self.steps:
            problems.append("steps is empty")
            return problems
        if len(self.steps) > 160:
            problems.append("too many steps")
        first_step = self.steps[0]
        first_action = str(first_step.get("action") or "") \
            if isinstance(first_step, dict) else ""
        if first_action not in ("expect", "launch", "map_op"):
            problems.append("skill must start with launch, map_op or a page check")
        actions = [str(step.get("action") or "") for step in self.steps
                   if isinstance(step, dict)]
        if actions.count("finish") != 1 or not actions or actions[-1] != "finish":
            problems.append("skill must end with exactly one finish step")

        app = ""
        if len(self.apps) != 1:
            problems.append("skill must target exactly one app")
        else:
            app = str(self.apps[0] or "").strip()
            if not _APP_PACKAGE_RE.match(app):
                problems.append(f"invalid app package {app!r}")
            elif app in _CHROME_PACKAGES:
                problems.append(f"app package {app!r} is system chrome")
        allowed_packages = ({app} if app else set()) | set(_CHROME_PACKAGES)

        names: set = set()
        for item in self.inputs:
            if not isinstance(item, dict):
                problems.append("input is not an object")
                continue
            name = str(item.get("name") or "")
            if not _INPUT_RE.match(name):
                problems.append(f"invalid input name {name!r}")
            if name in names:
                problems.append(f"duplicate input name {name!r}")
            names.add(name)
            label = str(item.get("label") or "").strip()
            if not label:
                problems.append(f"input {name!r} has no label")
            elif is_sensitive(label):
                problems.append(f"input {name!r} looks like a secret")
            default = item.get("default")
            if isinstance(default, str) and is_sensitive(default):
                problems.append(f"input {name!r} has a secret default")

        for index, step in enumerate(self.steps):
            if not isinstance(step, dict):
                problems.append(f"step {index}: not an object")
                continue
            action = str(step.get("action") or "")
            if action not in SKILL_ACTIONS:
                problems.append(f"step {index}: unsupported action {action!r}")
                continue

            for name in _placeholder_names(step):
                if name not in names:
                    problems.append(f"step {index}: unknown input {name!r}")

            package = str(step.get("package") or "").strip()
            if package:
                if not _PACKAGE_RE.match(package):
                    problems.append(f"step {index}: bad package {package!r}")
                elif package not in allowed_packages:
                    problems.append(
                        f"step {index}: package {package!r} is outside this skill's app"
                    )

            if action in ("launch", "map_op"):
                if not str(step.get("package") or "").strip():
                    problems.append(f"step {index}: {action} needs a package")
                elif app and package != app:
                    problems.append(
                        f"step {index}: {action} must use this skill's app {app!r}"
                    )
                if action == "map_op" and not str(step.get("op") or "").strip():
                    problems.append(f"step {index}: map_op needs an op")
            elif action == "tap_text":
                if not str(step.get("text") or "").strip():
                    problems.append(f"step {index}: tap_text needs text")
            elif action in ("tap", "long_press"):
                for key in ("x", "y"):
                    value = step.get(key)
                    if not _finite_number(value) or not 0 <= float(value) <= 1:
                        problems.append(f"step {index}: {action}.{key} must be 0..1")
            elif action == "swipe":
                for key in ("x1", "y1", "x2", "y2"):
                    value = step.get(key)
                    if not _finite_number(value) or not 0 <= float(value) <= 1:
                        problems.append(f"step {index}: swipe.{key} must be 0..1")
            elif action == "type":
                if "text" not in step or not isinstance(step.get("text"), str):
                    problems.append(f"step {index}: type needs text")
                if str(step.get("field") or "").strip() and is_sensitive(str(step.get("field"))):
                    problems.append(f"step {index}: field looks like a secret")
            elif action == "scroll":
                if str(step.get("direction") or "") not in ("up", "down", "left", "right"):
                    problems.append(f"step {index}: bad scroll direction")
            elif action == "key":
                if not str(step.get("key") or "").strip():
                    problems.append(f"step {index}: key needs a name")
            elif action == "wait":
                value = step.get("seconds", step.get("duration", 0))
                if not _finite_number(value) or not 0 < float(value) <= 60:
                    problems.append(f"step {index}: wait must be 0..60 seconds")
            elif action == "expect":
                if not (
                    str(step.get("package") or "").strip()
                    or str(step.get("screen") or "").strip()
                    or step.get("labels")
                ):
                    problems.append(f"step {index}: empty expect")
            elif action == "finish":
                if not isinstance(step.get("text", ""), str):
                    problems.append(f"step {index}: finish text must be a string")
        return problems

    def input_values(self, supplied: Dict[str, Any]) -> Dict[str, str]:
        """Resolve inputs, enforcing required fields; defaults are copied."""
        supplied = supplied if isinstance(supplied, dict) else {}
        resolved: Dict[str, str] = {}
        for spec in self.inputs:
            name = str(spec.get("name") or "")
            if name in supplied and supplied[name] is not None:
                value = str(supplied[name])
            else:
                value = str(spec.get("default") or "")
            if spec.get("required") and not value.strip():
                raise SkillError(f"missing input: {spec.get('label') or name}")
            resolved[name] = value
        return resolved

    def rendered_steps(self, values: Dict[str, str]) -> List[dict]:
        def replace(value: Any) -> Any:
            if isinstance(value, str):
                def sub(match):
                    name = match.group(1)
                    if name not in values:
                        raise SkillError(f"missing input: {name}")
                    return values[name]

                return _PLACEHOLDER_RE.sub(sub, value)
            if isinstance(value, dict):
                return {key: replace(item) for key, item in value.items()}
            if isinstance(value, list):
                return [replace(item) for item in value]
            return value

        return [replace(dict(step)) for step in self.steps]


class SkillStore:
    """Skills on disk, owned by the task server."""

    def __init__(self, directory: str) -> None:
        self.directory = directory or ""
        self._lock = _STORE_LOCK

    def _require(self) -> str:
        if not self.directory:
            raise SkillError("skills are disabled")
        return self.directory

    def _path(self, skill_id: str) -> str:
        if not _SKILL_ID_RE.match(skill_id or ""):
            raise SkillError("invalid skill id")
        return os.path.join(self._require(), skill_id + ".json")

    def list(self) -> List[Skill]:
        if not self.directory or not os.path.isdir(self.directory):
            return []
        with self._lock:
            out: List[Skill] = []
            for name in sorted(os.listdir(self.directory)):
                if not name.endswith(".json"):
                    continue
                try:
                    with open(os.path.join(self.directory, name), encoding="utf-8") as fh:
                        skill = Skill.from_dict(json.load(fh))
                except Exception:  # noqa: BLE001 - one bad file must not hide the rest
                    continue
                if skill.id != name[:-5]:
                    continue
                out.append(skill)
            out.sort(key=lambda item: (item.updated_at, item.created_at), reverse=True)
            return out

    def get(self, skill_id: str) -> Optional[Skill]:
        if not self.directory or not _SKILL_ID_RE.match(skill_id or ""):
            return None
        path = os.path.join(self.directory, skill_id + ".json")
        try:
            with open(path, encoding="utf-8") as fh:
                return Skill.from_dict(json.load(fh))
        except Exception:
            return None

    def create(self, skill: Skill) -> Skill:
        """Store a new draft as a trial skill.  Existing ids are never replaced."""
        directory = self._require()
        with self._lock:
            os.makedirs(directory, exist_ok=True)
            if not skill.id:
                skill.id = "skill-" + uuid.uuid4().hex[:10]
            skill.status = "trial"
            path = self._path(skill.id)
            if os.path.exists(path):
                raise SkillError("a skill with this id already exists")
            now = time.time()
            skill.created_at = skill.created_at or now
            skill.updated_at = now
            skill.version = max(1, int(skill.version or 1))
            skill.trial = default_trial()
            problems = skill.validate()
            if problems:
                raise SkillError("; ".join(problems))
            write_json(path, skill.to_dict())
            return skill

    def create_or_get_by_source(self, skill: Skill) -> Skill:
        """Create a skill, or return the one already saved for the same task.

        A save response can be lost after the file was written.  Compiling the
        same trace again makes a new id, so deduplicating by the source task id
        is what makes retrying that save safe instead of creating duplicates.
        """
        source = skill.source if isinstance(skill.source, dict) else {}
        task_id = str(source.get("task_id") or "")
        with self._lock:
            if task_id:
                for existing in self.list():
                    other = existing.source if isinstance(existing.source, dict) else {}
                    if str(other.get("task_id") or "") == task_id:
                        return existing
            return self.create(skill)

    def set_status(self, skill_id: str, status: str) -> Skill:
        if status not in STATUSES:
            raise SkillError("invalid status")
        with self._lock:
            skill = self.get(skill_id)
            if skill is None:
                raise SkillError("no such skill")
            skill.status = status
            if status == "active":
                # Re-enabling is a deliberate fresh start.  Leaving the old
                # consecutive-failure streak made the next single failure
                # disable the skill again.
                trial = dict(skill.trial or {})
                trial["consecutive_failure"] = 0
                skill.trial = trial
            skill.updated_at = time.time()
            write_json(self._path(skill_id), skill.to_dict())
            return skill

    def record_trial(self, skill_id: str, ok: bool, task_id: str = "") -> Optional[Skill]:
        """One clean run or one fallback; failures eventually disable the skill."""
        with self._lock:
            skill = self.get(skill_id)
            if skill is None:
                return None
            trial = dict(skill.trial or {})
            try:
                success = int(trial.get("success") or 0)
                failure = int(trial.get("failure") or 0)
                streak_ok = int(trial.get("consecutive_success") or 0)
                streak_bad = int(trial.get("consecutive_failure") or 0)
            except (TypeError, ValueError):
                success = failure = streak_ok = streak_bad = 0
            if ok:
                success += 1
                streak_ok += 1
                streak_bad = 0
            else:
                failure += 1
                streak_bad += 1
                streak_ok = 0
            trial.update({
                "success": success,
                "failure": failure,
                "consecutive_success": streak_ok,
                "consecutive_failure": streak_bad,
                "last_ok": bool(ok),
                "last_task": str(task_id or ""),
                "last_at": time.time(),
            })
            skill.trial = trial
            if not ok and streak_bad >= 2:
                skill.status = "disabled"
            elif ok and skill.status == "trial" and streak_ok >= 3:
                # Three clean runs are enough to leave trial; a manual enable
                # before that remains possible under the same rules.
                skill.status = "active"
            skill.updated_at = time.time()
            write_json(self._path(skill_id), skill.to_dict())
            return skill

    def delete(self, skill_id: str) -> None:
        with self._lock:
            path = self._path(skill_id)
            if not os.path.exists(path):
                raise SkillError("no such skill")
            os.remove(path)


def _language_is_chinese(task: str) -> bool:
    cjk = len(re.findall(r"[\u4e00-\u9fff]", task or ""))
    latin = len(re.findall(r"[A-Za-z]", task or ""))
    return cjk >= latin


def _clean_title(task: str) -> str:
    title = " ".join(str(task or "").split())
    if len(title) > 48:
        title = title[:47].rstrip() + "…"
    return title or ("技能" )


def _normalized(value: float) -> float:
    return round(float(value), 4)


def compile_skill(
    trace: Iterable[dict],
    *,
    task: str = "",
    answer: str = "",
    task_id: str = "",
) -> Skill:
    """Turn the normalized action trace of one successful run into a draft.

    The compiler is deterministic: it never invents a step, never calls a
    model and never changes a map.  It turns typed values into inputs, removes
    the finish marker, and converts the recorded screen snapshots into
    ``expect`` steps.  The user gets the final say before the draft is saved.
    """
    raw_entries = list(trace or [])
    if not raw_entries:
        raise SkillError("没有可学习的步骤")

    entries: List[dict] = []
    packages: set = set()
    for raw in raw_entries:
        if not isinstance(raw, dict):
            continue
        action = str(raw.get("action") or "")
        if action == "finish":
            entries.append(raw)
            continue
        if action in _UNSAFE_ACTIONS:
            raise SkillError("任务包含暂不支持自动化的动作：" + action)
        if action not in SKILL_ACTIONS:
            raise SkillError("未知动作：" + (action or "(empty)"))
        before = raw.get("before") if isinstance(raw.get("before"), dict) else {}
        # A `launch` is the transition *to* its target app.  Counting the
        # package before it made every skill that starts from another app look
        # like a two-app task, and the two-app rule then refused it.
        if action in ("launch", "map_op"):
            package = str(raw.get("package") or "")
        else:
            package = str(before.get("package") or raw.get("package") or "")
        if package:
            packages.add(package)
        entries.append(raw)
    if not any(str(item.get("action") or "") != "finish" for item in entries):
        raise SkillError("这次任务没有可继续执行的动作")

    packages -= _CHROME_PACKAGES
    if len(packages) > 1:
        raise SkillError("目前只支持单个 App 的技能")
    if not packages:
        raise SkillError("找不到目标 App")
    apps = sorted(packages)

    # -- inputs ---------------------------------------------------------
    inputs: List[dict] = []
    input_by_text: Dict[str, str] = {}
    last_label = ""
    generic = "输入内容" if _language_is_chinese(task) else "Input"
    for raw in entries:
        action = str(raw.get("action") or "")
        if action == "tap_text":
            last_label = str(raw.get("text") or "").strip()
        if action != "type":
            continue
        value = raw.get("text")
        value = "" if value is None else str(value)
        field = str(raw.get("field") or "").strip() or last_label or generic
        if raw.get("sensitive") or is_sensitive(field) or is_sensitive(value):
            raise SkillError("输入里包含密码或验证码，不能保存为技能")
        if not value:
            raise SkillError("空输入无法做成技能输入")
        if value not in input_by_text:
            name = "input%d" % (len(inputs) + 1)
            while name in input_by_text.values():
                name += "_"
            if is_sensitive(field):
                field = generic
            inputs.append({"name": name, "label": field, "required": True})
            input_by_text[value] = name

    # -- steps and state checks ----------------------------------------
    steps: List[dict] = []
    verified: Optional[Tuple[str, str]] = None
    for raw in entries:
        action = str(raw.get("action") or "")
        before = raw.get("before") if isinstance(raw.get("before"), dict) else {}
        before_key = (
            str(before.get("package") or ""),
            str(before.get("screen") or ""),
        )
        if action not in ("finish", "launch", "map_op"):
            if not any(before_key):
                # Map-search traces record type/key steps with a package but
                # no screenshot snapshot.  A package check is still useful;
                # an action with no state at all cannot be safely replayed.
                fallback_package = str(raw.get("package") or "").strip()
                if fallback_package:
                    before = {"package": fallback_package, "screen": ""}
                    before_key = (fallback_package, "")
                else:
                    raise SkillError(
                        "动作缺少页面状态，无法生成页面检查：" + (action or "(empty)")
                    )
            if before_key != verified:
                steps.append(_expect_step(before))
                verified = before_key

        if action == "finish":
            if any(before_key) and before_key != verified:
                steps.append(_expect_step(before))
                verified = before_key
            continue

        if action == "tap_text":
            text = str(raw.get("text") or "")
            # A search suggestion or result often repeats the query.  Keeping
            # that literal would make the skill tap yesterday's query when the
            # user supplies a different input, so reuse the input when the
            # labels match exactly.
            if text in input_by_text:
                text = "{{%s}}" % input_by_text[text]
            steps.append({"action": "tap_text", "text": text})
        elif action == "tap":
            steps.append({
                "action": "tap",
                "x": _normalized(raw.get("x", 0.5)),
                "y": _normalized(raw.get("y", 0.5)),
            })
        elif action == "long_press":
            step = {
                "action": "long_press",
                "x": _normalized(raw.get("x", 0.5)),
                "y": _normalized(raw.get("y", 0.5)),
            }
            if _finite_number(raw.get("duration_ms")):
                step["duration_ms"] = int(raw.get("duration_ms"))
            steps.append(step)
        elif action == "swipe":
            steps.append({
                "action": "swipe",
                "x1": _normalized(raw.get("x1", 0.5)),
                "y1": _normalized(raw.get("y1", 0.5)),
                "x2": _normalized(raw.get("x2", 0.5)),
                "y2": _normalized(raw.get("y2", 0.5)),
            })
        elif action == "type":
            value = str(raw.get("text") or "")
            step = {"action": "type", "text": "{{%s}}" % input_by_text[value]}
            field = str(raw.get("field") or "").strip()
            if field:
                step["field"] = field
            steps.append(step)
        elif action == "scroll":
            steps.append({
                "action": "scroll",
                "direction": str(raw.get("direction") or "down"),
            })
        elif action == "key":
            steps.append({"action": "key", "key": str(raw.get("key") or "")})
            if str(raw.get("key") or "").strip().upper() in ("ENTER", "RETURN"):
                # The normal map path sleeps and settles after Enter; a skill
                # that checked the next screen immediately failed before the
                # search results had arrived.
                steps.append({"action": "wait", "seconds": 1.5})
        elif action == "back":
            steps.append({"action": "back"})
        elif action == "home":
            steps.append({"action": "home"})
        elif action == "wait":
            seconds = raw.get("seconds", raw.get("duration", 1.0))
            if not _finite_number(seconds) or not 0 < float(seconds) <= 60:
                seconds = 1.0
            steps.append({"action": "wait", "seconds": float(seconds)})
        elif action == "launch":
            package = str(raw.get("package") or "")
            if not package:
                raise SkillError("launch 缺少 package")
            steps.append({"action": "launch", "package": package})
        elif action == "map_op":
            package = str(raw.get("package") or "")
            op = str(raw.get("op") or "")
            if not package or not op:
                raise SkillError("map_op 缺少 package 或 op")
            steps.append({"action": "map_op", "package": package, "op": op})
        else:
            raise SkillError("未知动作：" + action)

        if action in ("launch", "map_op"):
            verified = None

    finish = "已完成。" if _language_is_chinese(task) else "Done."
    steps.append({"action": "finish", "text": finish})

    skill = Skill(
        id="skill-" + uuid.uuid4().hex[:10],
        title=_clean_title(task),
        steps=steps,
        status="trial",
        inputs=inputs,
        apps=apps,
        source={"kind": "task", "task_id": str(task_id or ""), "task": str(task or "")},
        trial=default_trial(),
        version=1,
        created_at=time.time(),
        updated_at=time.time(),
        fallback="agent",
    )
    problems = skill.validate()
    if problems:
        raise SkillError("; ".join(problems))
    return skill


def _expect_step(snapshot: dict) -> dict:
    step = {"action": "expect"}
    package = str(snapshot.get("package") or "").strip()
    screen = str(snapshot.get("screen") or "").strip()
    if package:
        step["package"] = package
    if screen:
        step["screen"] = screen
    return step


def _task_id_ok(task_id: str) -> bool:
    return bool(_TASK_ID_RE.match(task_id or ""))


def save_trace(
    directory: str,
    task_id: str,
    *,
    task: str,
    answer: str,
    trace: List[dict],
    keep: int = 20,
) -> str:
    """Persist one successful run's trace so the app can turn it into a skill."""
    if not directory or not _task_id_ok(task_id):
        return ""
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, task_id + ".json")
    write_json(path, {
        "schema": TRACE_SCHEMA,
        "task_id": task_id,
        "task": task,
        "created_at": time.time(),
        "trace": trace,
    })
    try:
        files = sorted(
            (os.path.join(directory, name) for name in os.listdir(directory)
             if name.endswith(".json")),
            key=os.path.getmtime,
            reverse=True,
        )
        cutoff = time.time() - TRACE_TTL_SECONDS
        for old in files[:]:
            try:
                if os.path.getmtime(old) < cutoff:
                    os.remove(old)
                    files.remove(old)
            except OSError:
                pass
        for old in files[keep:]:
            os.remove(old)
    except OSError:
        pass
    return path


def load_trace(directory: str, task_id: str) -> Optional[dict]:
    if not directory or not _task_id_ok(task_id):
        return None
    path = os.path.join(directory, task_id + ".json")
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def delete_trace(directory: str, task_id: str) -> None:
    if not directory or not _task_id_ok(task_id):
        return
    try:
        os.remove(os.path.join(directory, task_id + ".json"))
    except OSError:
        pass


def compile_trace_file(directory: str, task_id: str) -> Skill:
    data = load_trace(directory, task_id)
    if not data:
        raise SkillError("这条任务的轨迹已经过期，请重新执行一次任务")
    return compile_skill(
        data.get("trace") or [],
        task=str(data.get("task") or ""),
        answer=str(data.get("answer") or ""),
        task_id=task_id,
    )


def _state_matches(snapshot: dict, expected: dict) -> Tuple[bool, str]:
    want_pkg = str(expected.get("package") or "").strip()
    want_screen = str(expected.get("screen") or "").strip()
    got_pkg = str(snapshot.get("package") or "").strip()
    got_screen = str(snapshot.get("screen") or "").strip()
    if want_pkg and got_pkg != want_pkg:
        return False, "屏幕不在 %s（实际 %s）" % (want_pkg, got_pkg or "未知")
    if want_screen and got_screen != want_screen:
        return False, "没有回到地图页面 %s（实际 %s）" % (want_screen, got_screen or "未知")
    labels = expected.get("labels") or []
    if labels:
        return True, ""  # checked by the caller with the XML
    return True, ""


class SkillRunner:
    """Execute a skill through the same deterministic primitives as the agent.

    It deliberately returns ``None`` for a failed skill: the Agent then keeps
    the run alive by falling back to the normal map/VLM loop.  Only success and
    cancellation come back as TaskResults.
    """

    def __init__(self, agent) -> None:
        self.agent = agent
        self.round = 0

    # -- helpers ---------------------------------------------------------

    def _state(self) -> Tuple[dict, str]:
        xml = self.agent.device.dump_ui()
        self.agent._screen_hint(xml)
        snapshot = dict(getattr(self.agent, "_screen_snapshot", {}) or {})
        return snapshot, xml

    def _step(self, action: str, detail: str = "") -> None:
        from .agent import Step

        self.round += 1
        self.agent._round_no = self.round
        self.agent.steps.append(Step(self.round, "skill", action, detail[:80]))
        self.agent._touch()

    def _fail(self, action: str, why: str) -> None:
        self._step("failed", f"{action}: {why}")
        self.agent.history.append("skill failed at %s: %s" % (action, why))

    def _settle(self, action: str) -> None:
        changing = set(getattr(self.agent, "SCREEN_CHANGING", ())) | {"key", "wait"}
        if action in changing:
            try:
                self.agent._settle()
            except Exception:  # noqa: BLE001 - settling is best-effort
                pass
        self.agent._touch()

    def _guard(self, action: str, check_escape: bool = True) -> bool:
        """Refuse to keep replaying a screen that needs a person or escaped."""
        try:
            xml = self.agent.device.dump_ui()
        except Exception:  # noqa: BLE001
            self._fail(action, "看不到当前屏幕")
            return True
        try:
            from .agent import CHALLENGE_RE

            if CHALLENGE_RE.search(xml or ""):
                self._fail(action, "页面出现安全验证")
                return True
        except Exception:  # noqa: BLE001 - the next check is still useful
            pass
        if check_escape:
            try:
                if self.agent._check_escape(self.round):
                    self._fail(action, "页面跑到了你的屏幕上")
                    return True
            except Exception:  # noqa: BLE001 - fail-open here would be worse
                self._fail(action, "无法确认页面还在虚拟屏上")
                return True
        return False

    def _launch(self, package: str) -> bool:
        try:
            current = self.agent.device.current_app()
        except Exception:  # noqa: BLE001
            current = ""
        if current == package:
            return True
        return bool(self.agent._execute_action("launch", [package]))

    def _map_op(self, package: str, op_id: str) -> bool:
        try:
            hands_off = getattr(self.agent.device, "_is_hands_off", None)
            if callable(hands_off) and hands_off():
                self.agent.history.append("skill map_op: not available in hands-off mode")
                return False
        except Exception:  # noqa: BLE001 - the check is advisory
            pass
        app_map = next((m for m in self.agent.maps if m.package == package), None)
        if app_map is None:
            self.agent.history.append("skill map_op: no map for %s" % package)
            return False
        try:
            keep, _held = self.agent._risky_maps([app_map])
        except Exception:  # noqa: BLE001 - risk safety must fail closed
            keep = []
        if not keep:
            self.agent.history.append("skill map_op: risk-marked app")
            return False
        until = getattr(self.agent, "_challenge_until", {}).get(package, 0)
        if until and until > time.time():
            self.agent.history.append("skill map_op: app is in captcha cooldown")
            return False
        user_packages = set(getattr(getattr(self.agent, "config", None),
                                    "user_display_packages", ()) or ())
        recorded_on_user = getattr(app_map, "display", None) == 0
        if package in user_packages and not recorded_on_user:
            self.agent.history.append(
                "skill map_op: app runs on the user's display; use the GUI path"
            )
            return False
        op = self.agent._ops(app_map).get(op_id)
        if op is None:
            self.agent.history.append("skill map_op: no operation %s" % op_id)
            return False
        # A map operation may contain a money tap.  The full agent checks it
        # before routing; a skill must not bypass that check.
        for step in op.macro:
            label = str(step.get("text") or "")
            if step.get("action") == "tap" and label and self.agent._spends_money(label):
                if not self.agent._confirm_spending(label):
                    return False
        replay = self.agent._replay(app_map, op)
        if not replay.ok:
            self.agent.history.append("skill map_op failed: %s" % replay.error)
            return False
        try:
            self.agent._settle()
            if op.target_screen:
                landed = self.agent._landed(app_map)
                if landed is not None and landed != op.target_screen:
                    self.agent.history.append(
                        "skill map_op landed on %s, expected %s" % (landed, op.target_screen)
                    )
                    return False
        except Exception as exc:  # noqa: BLE001 - cannot verify means fallback
            self.agent.history.append("skill map_op verification failed: %s" % exc)
            return False
        return True

    def _expect(self, step: dict) -> bool:
        snapshot, xml = self._state()
        try:
            from .agent import CHALLENGE_RE

            if CHALLENGE_RE.search(xml or ""):
                return False
        except Exception:  # noqa: BLE001 - the page check still runs
            pass
        if not _state_matches(snapshot, step)[0]:
            return False
        labels = step.get("labels") or []
        for label in labels:
            if str(label) not in (xml or ""):
                return False
        return True

    def _type_target_ok(self, step: dict) -> bool:
        try:
            xml = self.agent.device.dump_ui()
            info = self.agent._field_info(xml)
        except Exception:  # noqa: BLE001 - inability to identify is fallback
            return False
        if info.get("sensitive"):
            return False
        wanted = str(step.get("field") or "").strip().casefold()
        if not wanted:
            return True
        current = str(info.get("label") or "").strip().casefold()
        return bool(current) and current == wanted

    # -- public ----------------------------------------------------------

    def run(self, skill, supplied: Dict[str, Any]):
        """Run a skill. Returns None when the caller should fall back."""
        try:
            values = skill.input_values(supplied or {})
            steps = skill.rendered_steps(values)
        except Exception as exc:  # noqa: BLE001
            self.agent.history.append("skill: %s" % exc)
            self._fail("prepare", str(exc))
            return None

        apps = getattr(skill, "apps", None) or []
        if apps:
            self.agent._driving_package = str(apps[0])
        if self._guard("start", check_escape=False):
            return None

        for step in steps:
            if self.agent.cancelled():
                return self.agent._result(False, "已取消", "cancelled", self.round)
            action = str(step.get("action") or "")
            try:
                if action == "expect":
                    if not self._expect(step):
                        self._fail("expect", "当前页面和录制时不一样")
                        return None
                    continue
                if action == "finish":
                    answer = str(step.get("text") or "已完成。")
                    return self.agent._result(True, answer, "skill", self.round)
                if action == "launch":
                    ok = self._launch(str(step.get("package") or ""))
                elif action == "map_op":
                    ok = self._map_op(str(step.get("package") or ""), str(step.get("op") or ""))
                elif action == "tap_text":
                    ok = bool(self.agent._execute_action("tap_text", [str(step.get("text") or "")]))
                elif action == "tap":
                    ok = bool(self.agent._execute_action("tap", [step.get("x", 0.5), step.get("y", 0.5)]))
                elif action == "long_press":
                    args = [step.get("x", 0.5), step.get("y", 0.5)]
                    if "duration_ms" in step:
                        args.append(step.get("duration_ms"))
                    ok = bool(self.agent._execute_action("long_press", args))
                elif action == "swipe":
                    ok = bool(self.agent._execute_action(
                        "swipe",
                        [step.get("x1", 0.5), step.get("y1", 0.5),
                         step.get("x2", 0.5), step.get("y2", 0.5)],
                    ))
                elif action == "type":
                    if not self._type_target_ok(step):
                        self._fail(action, "当前输入框与录制时不同")
                        return None
                    ok = bool(self.agent._execute_action("type", [str(step.get("text") or "")]))
                elif action == "scroll":
                    ok = bool(self.agent._execute_action("scroll", [str(step.get("direction") or "down")]))
                elif action == "key":
                    ok = bool(self.agent.device.press_key(str(step.get("key") or "")))
                elif action == "back":
                    ok = bool(self.agent._execute_action("back", []))
                elif action == "home":
                    ok = bool(self.agent._execute_action("home", []))
                elif action == "wait":
                    ok = bool(self.agent._execute_action("wait", [step.get("seconds", 1.0)]))
                else:
                    ok = False
            except Exception as exc:  # noqa: BLE001 - a skill failure must fall back
                if self.agent.cancelled():
                    return self.agent._result(False, "已取消", "cancelled", self.round)
                self.agent.history.append("skill exception at %s: %s" % (action, exc))
                self._fail(action, type(exc).__name__)
                return None
            if not ok:
                if self.agent.cancelled():
                    return self.agent._result(False, "已取消", "cancelled", self.round)
                self._fail(action, "没能在当前页面上执行")
                return None
            self._step(action, _detail_for(step))
            self._settle(action)
            if self._guard(action):
                return None

        self._fail("finish", "技能没有收尾步骤")
        return None


def _detail_for(step: dict) -> str:
    action = str(step.get("action") or "")
    if action in ("tap_text",):
        return str(step.get("text") or "")
    if action == "launch":
        return str(step.get("package") or "")
    if action == "map_op":
        return str(step.get("op") or "")
    if action == "type":
        return str(step.get("field") or "输入文字")
    if action == "scroll":
        return str(step.get("direction") or "")
    return ""
