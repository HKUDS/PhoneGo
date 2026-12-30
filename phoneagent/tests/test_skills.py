"""Skills learned from a successful task: trace, store, replay, fallback."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import requests

from phoneagent import risk, server
from phoneagent.core.agent import AgentConfig, PhoneAgent, Step, TaskResult
from phoneagent.core.app_map import AppMap
from phoneagent.core.llm import MockLLM
from phoneagent.core.skills import (
    Skill,
    SkillError,
    SkillRunner,
    SkillStore,
    compile_skill,
    save_trace,
)
from phoneagent.devices.mock import MockDevice

SETTINGS_XML = (
    '<hierarchy rotation="0">'
    '<node text="Mock Screen" package="com.android.settings" bounds="[0,0][400,200]" />'
    '<node text="搜索" clickable="true" package="com.android.settings" '
    'bounds="[0,200][400,400]" />'
    '<node class="EditText" text="" hint="搜索" editable="true" focused="true" '
    'package="com.android.settings" bounds="[0,400][400,600]" />'
    "</hierarchy>"
)


def _trace():
    return [
        {"action": "launch", "package": "com.android.settings",
         "before": {"package": "com.miui.home", "screen": ""}},
        {"action": "tap_text", "text": "搜索",
         "before": {"package": "com.android.settings", "screen": "screen_0"}},
        {"action": "type", "text": "蓝牙", "field": "搜索",
         "before": {"package": "com.android.settings", "screen": "screen_3"}},
        {"action": "finish", "before": {"package": "com.android.settings", "screen": "screen_3"}},
    ]


def _plain_trace():
    """The same flow without map screen ids, for a device with no app maps."""
    return [
        {"action": "launch", "package": "com.android.settings",
         "before": {"package": "com.miui.home", "screen": ""}},
        {"action": "tap_text", "text": "搜索",
         "before": {"package": "com.android.settings", "screen": ""}},
        {"action": "type", "text": "蓝牙", "field": "搜索",
         "before": {"package": "com.android.settings", "screen": ""}},
        {"action": "finish", "before": {"package": "com.android.settings", "screen": ""}},
    ]


def test_compile_turns_a_typed_value_into_an_input_and_keeps_screen_checks():
    skill = compile_skill(
        [
            {"action": "launch", "package": "com.android.settings",
             "before": {"package": "com.miui.home", "screen": ""}},
            {"action": "tap_text", "text": "搜索",
             "before": {"package": "com.android.settings", "screen": "screen_0"}},
            {"action": "type", "text": "蓝牙", "field": "搜索",
             "before": {"package": "com.android.settings", "screen": "screen_3"}},
            {"action": "finish", "before": {"package": "com.android.settings", "screen": "screen_3"}},
        ],
        task="在设置里搜索蓝牙",
        task_id="abc",
    )

    assert skill.status == "trial"
    assert skill.apps == ["com.android.settings"]
    assert skill.inputs == [{"name": "input1", "label": "搜索", "required": True}]
    actions = [step["action"] for step in skill.steps]
    assert actions == ["launch", "expect", "tap_text", "expect", "type", "finish"]
    assert skill.steps[1] == {"action": "expect", "package": "com.android.settings",
                             "screen": "screen_0"}
    assert skill.steps[2]["action"] == "tap_text"
    assert skill.steps[3]["screen"] == "screen_3"
    assert skill.steps[4]["text"] == "{{input1}}"
    assert "蓝牙" not in json.dumps(skill.steps, ensure_ascii=False)


def test_compile_refuses_a_password_field():
    with pytest.raises(SkillError):
        compile_skill(
            [
                {"action": "type", "text": "hunter2", "field": "密码",
                 "sensitive": False, "before": {"package": "com.android.settings"}},
                {"action": "finish", "before": {"package": "com.android.settings"}},
            ],
            task="登录",
        )
    with pytest.raises(SkillError):
        compile_skill(
            [
                {"action": "type", "text": "123456", "field": "验证码",
                 "sensitive": True, "before": {"package": "com.android.settings"}},
                {"action": "finish", "before": {"package": "com.android.settings"}},
            ],
            task="登录",
        )


def test_compile_refuses_shell_and_cross_app_traces():
    with pytest.raises(SkillError):
        compile_skill(
            [
                {"action": "tap_text", "text": "x",
                 "before": {"package": "com.android.settings"}},
                {"action": "shell", "before": {"package": "com.android.settings"}},
            ],
            task="x",
        )
    with pytest.raises(SkillError):
        compile_skill(
            [
                {"action": "tap_text", "text": "x",
                 "before": {"package": "com.android.settings"}},
                {"action": "tap_text", "text": "y",
                 "before": {"package": "com.other.app"}},
            ],
            task="x",
        )


def test_launch_from_another_app_is_not_a_cross_app_skill():
    skill = compile_skill(
        [
            {"action": "launch", "package": "com.android.settings",
             "before": {"package": "com.example.other", "screen": ""}},
            {"action": "tap_text", "text": "搜索",
             "before": {"package": "com.android.settings", "screen": ""}},
            {"action": "finish", "before": {"package": "com.android.settings", "screen": ""}},
        ],
        task="打开设置并搜索",
    )
    assert skill.apps == ["com.android.settings"]


def test_compile_rejects_an_action_without_any_page_state():
    with pytest.raises(SkillError):
        compile_skill(
            [
                {"action": "launch", "package": "com.android.settings",
                 "before": {"package": "com.miui.home"}},
                {"action": "tap", "x": 0.5, "y": 0.5, "before": {}},
                {"action": "finish", "before": {}},
            ],
            task="打开设置",
        )


def test_compile_adds_package_check_and_waits_after_map_search_enter():
    skill = compile_skill(
        [
            {"action": "map_op", "package": "com.android.settings",
             "op": "settings_search_settings"},
            {"action": "type", "text": "蓝牙", "field": "搜索",
             "package": "com.android.settings", "source": "route"},
            {"action": "key", "key": "ENTER", "package": "com.android.settings",
             "source": "route"},
            {"action": "finish",
             "before": {"package": "com.android.settings", "screen": "screen_3"}},
        ],
        task="在设置里搜索蓝牙",
    )
    actions = [step["action"] for step in skill.steps]
    assert actions[:2] == ["map_op", "expect"]
    assert "wait" in actions
    key_index = actions.index("key")
    assert actions[key_index + 1] == "wait"
    assert any(step.get("package") == "com.android.settings"
               for step in skill.steps if step["action"] == "expect")


def test_compile_reuses_a_typed_value_in_a_later_tap_label():
    skill = compile_skill(
        [
            {"action": "type", "text": "蓝牙", "field": "搜索",
             "before": {"package": "com.android.settings"}},
            {"action": "tap_text", "text": "蓝牙",
             "before": {"package": "com.android.settings"}},
            {"action": "finish", "before": {"package": "com.android.settings"}},
        ],
        task="在设置里搜索蓝牙",
    )
    assert any(step["action"] == "tap_text" and step["text"] == "{{input1}}"
               for step in skill.steps)
    assert "蓝牙" not in json.dumps(skill.steps, ensure_ascii=False)


def test_compile_keeps_the_full_task_for_fallback():
    task = ("打开设置，进入蓝牙页面，搜索名为 MyHeadphones 的设备并点击它，"
            "然后确认连接，最后返回设置主页")
    skill = compile_skill(_plain_trace(), task=task, task_id="task-fallback")
    assert skill.source["task"] == task
    fallback = PhoneAgent._skill_fallback_text(
        "运行技能：" + skill.title, skill, {"input1": "MyHeadphones"}
    )
    assert task in fallback
    assert "MyHeadphones" in fallback


def test_password_detection_fails_closed_without_an_editable_node():
    xml = ('<hierarchy rotation="0">'
           '<node text="登录" package="com.android.settings" '
           'bounds="[0,0][400,200]" /></hierarchy>')
    assert PhoneAgent._field_info(xml)["sensitive"] is True

    device = MockDevice(ui_xml=xml)
    agent = PhoneAgent(device, [], MockLLM(text_responses=[], vision_responses=[]),
                       config=AgentConfig(macro_enabled=False, include_ui_text=True),
                       sleep=lambda _s: None)
    agent._trace_record_action("type", ["hunter2"], True,
                               {"package": "com.android.settings"}, xml)
    assert agent._trace_incomplete is True
    assert agent.trace == []


def test_ime_window_does_not_become_the_app_package():
    ime = ('<node text="key" package="com.sohu.inputmethod.sogou.xiaomi" '
           'bounds="[0,0][100,100]" />')
    app = ('<node text="Search" package="com.android.settings" '
           'bounds="[0,0][400,100]" />')
    xml = '<hierarchy rotation="0">' + ime * 30 + app + "</hierarchy>"
    agent = PhoneAgent(MockDevice(ui_xml=xml), [], MockLLM(
        text_responses=[], vision_responses=[]),
        config=AgentConfig(macro_enabled=False, include_ui_text=True),
        sleep=lambda _s: None)
    assert agent._page_package(xml) == "com.android.settings"


def test_skill_runner_refuses_risk_marked_map_and_changed_type_field(tmp_path):
    settings = (Path(__file__).resolve().parents[2] / "phonecli_android"
                / "app_maps" / "settings_android.yaml")
    risk_path = tmp_path / "risks.json"
    risk.mark(str(risk_path), "com.android.settings", "review")
    device = MockDevice(ui_xml=SETTINGS_XML)
    agent = PhoneAgent(
        device, [AppMap(str(settings))],
        MockLLM(text_responses=[], vision_responses=[]),
        config=AgentConfig(macro_enabled=True, include_ui_text=True,
                           risk_path=str(risk_path)),
        sleep=lambda _s: None,
    )
    runner = SkillRunner(agent)
    assert runner._map_op(
        "com.android.settings", "settings_network__amp__internet_internet_settings"
    ) is False
    assert any("risk" in line for line in agent.history)

    unmarked = PhoneAgent(
        device, [], MockLLM(text_responses=[], vision_responses=[]),
        config=AgentConfig(macro_enabled=False, include_ui_text=True),
        sleep=lambda _s: None,
    )
    target = SkillRunner(unmarked)
    assert target._type_target_ok({"field": "搜索"}) is True
    assert target._type_target_ok({"field": "其他"}) is False


def test_solved_challenge_and_resume_step_are_not_learnable(tmp_path):
    agent = PhoneAgent(
        MockDevice(ui_xml=SETTINGS_XML), [],
        MockLLM(text_responses=[], vision_responses=[]),
        config=AgentConfig(macro_enabled=False, include_ui_text=True),
        sleep=lambda _s: None,
    )
    agent._driving_package = "com.android.settings"
    result = agent._challenged(1, allow_resume=False)
    assert result.ok is False
    assert agent._trace_incomplete is True

    class TraceAgent:
        trace = _trace()
        _trace_incomplete = False

    config = server.ServerConfig(
        device_factory=lambda: None, llm_factory=lambda: None,
        trace_dir=str(tmp_path / "traces"),
    )
    result = TaskResult(ok=True, answer="done", steps=[
        Step(1, "resume", "com.android.settings", "the user finished the verification")
    ])
    offered, reason = server._save_skill_candidate(
        "task-challenge", "在设置里搜索蓝牙", config, TraceAgent(), result
    )
    assert offered is False
    assert "人工" in reason or "跨屏" in reason

    offered, reason = server._save_skill_candidate(
        "task-question", "查一下明天北京天气", config, TraceAgent(),
        TaskResult(ok=True, answer="晴", steps=[]),
    )
    assert offered is False
    assert "查询型" in reason


def test_validate_enforces_one_app_and_safe_packages():
    base = compile_skill(_trace(), task="在设置里搜索蓝牙").to_dict()
    multi = json.loads(json.dumps(base))
    multi["apps"] = ["com.android.settings", "com.other.app"]
    assert any("exactly one app" in item
               for item in Skill.from_dict(multi).validate())

    injected = json.loads(json.dumps(base))
    injected["steps"][0]["package"] = "com.android.settings;touch /sdcard/x"
    assert any("bad package" in item
               for item in Skill.from_dict(injected).validate())

    cross = json.loads(json.dumps(base))
    cross["steps"][0]["package"] = "com.other.app"
    assert any("outside this skill's app" in item or "must use this skill's app" in item
               for item in Skill.from_dict(cross).validate())


def test_validate_requires_a_page_anchor_and_a_final_finish():
    base = compile_skill(_trace(), task="在设置里搜索蓝牙").to_dict()
    no_anchor = json.loads(json.dumps(base))
    no_anchor["steps"] = [
        {"action": "tap_text", "text": "搜索"},
        {"action": "finish", "text": "done"},
    ]
    assert any("must start" in item
               for item in Skill.from_dict(no_anchor).validate())

    no_finish = json.loads(json.dumps(base))
    no_finish["steps"] = [step for step in no_finish["steps"]
                          if step["action"] != "finish"]
    assert any("finish" in item
               for item in Skill.from_dict(no_finish).validate())


def test_store_reuses_a_skill_for_the_same_source_task(tmp_path):
    store = SkillStore(str(tmp_path / "skills"))
    first = store.create_or_get_by_source(
        compile_skill(_trace(), task="在设置里搜索蓝牙", task_id="same-task")
    )
    second = store.create_or_get_by_source(
        compile_skill(_trace(), task="在设置里搜索蓝牙", task_id="same-task")
    )
    assert first.id == second.id
    assert len(store.list()) == 1


def test_store_forces_trial_and_failure_streak_disables(tmp_path):
    store = SkillStore(str(tmp_path / "skills"))
    skill = compile_skill(_trace(), task="在设置里搜索蓝牙")
    saved = store.create(skill)
    assert saved.status == "trial"
    assert saved.trial["success"] == 0

    saved = store.record_trial(saved.id, True, "t1")
    assert saved.status == "trial"
    assert saved.trial["success"] == 1
    assert saved.trial["consecutive_success"] == 1

    saved = store.record_trial(saved.id, False, "t2")
    assert saved.status == "trial"
    assert saved.trial["consecutive_failure"] == 1
    saved = store.record_trial(saved.id, False, "t3")
    assert saved.status == "disabled"
    assert saved.trial["failure"] == 2

    assert store.get(saved.id).status == "disabled"
    assert Skill.from_dict(saved.to_dict()).validate() == []

    # A deliberate re-enable starts a fresh failure budget.
    active = store.set_status(saved.id, "active")
    assert active.trial["consecutive_failure"] == 0
    after_one = store.record_trial(saved.id, False, "t4")
    assert after_one.status == "active"
    assert after_one.trial["consecutive_failure"] == 1


def test_three_clean_runs_promote_a_trial_skill(tmp_path):
    store = SkillStore(str(tmp_path / "skills"))
    skill = compile_skill(_trace(), task="在设置里搜索蓝牙")
    saved = store.create(skill)
    assert saved.status == "trial"

    saved = store.record_trial(saved.id, True, "ok-1")
    saved = store.record_trial(saved.id, True, "ok-2")
    assert saved.status == "trial"
    saved = store.record_trial(saved.id, True, "ok-3")
    assert saved.status == "active"
    assert saved.trial["consecutive_success"] == 3


def test_skill_replays_with_no_model_call_and_falls_back_when_a_target_is_gone():
    skill = compile_skill(_plain_trace(), task="在设置里搜索蓝牙")
    device = MockDevice(ui_xml=SETTINGS_XML)
    llm = MockLLM(text_responses=[], vision_responses=[])
    agent = PhoneAgent(device, [], llm,
                       config=AgentConfig(macro_enabled=False, include_ui_text=True),
                       sleep=lambda _s: None)
    result = agent.run("运行技能：在设置里搜索蓝牙", skill=skill,
                       skill_inputs={"input1": "蓝牙"})

    assert result.ok
    assert result.reason == "skill"
    assert agent._skill_outcome == "ok"
    assert len(llm.calls) == 0
    assert any(step.kind == "skill" for step in result.steps)
    assert ("input_text", ("蓝牙",), {}) in device.calls

    # Removing the target makes the skill fall back; the ordinary agent then
    # finishes.  The skill trace is not offered from a skill run by the server,
    # but the outcome flag still tells the server to count a trial failure.
    bad = compile_skill(_plain_trace(), task="在设置里搜索蓝牙")
    bad_device = MockDevice(ui_xml=(
        '<hierarchy rotation="0">'
        '<node text="Mock Screen" package="com.android.settings" bounds="[0,0][400,200]" />'
        '</hierarchy>'
    ))
    fallback = MockLLM(text_responses=["NEED_VLM: x"],
                       vision_responses=['Action: finish("fallback done")'])
    fallback_agent = PhoneAgent(bad_device, [], fallback,
                                config=AgentConfig(macro_enabled=False, include_ui_text=True),
                                sleep=lambda _s: None)
    result = fallback_agent.run("在设置里搜索蓝牙", skill=bad, skill_inputs={"input1": "蓝牙"})
    assert result.ok
    assert result.answer == "fallback done"
    assert fallback_agent._skill_outcome == "fallback"
    assert fallback_agent._skill_attempted is True


def test_skill_can_reuse_a_map_operation():
    """A learned skill may borrow an AppMap operation without rewriting the map."""
    settings = (Path(__file__).resolve().parents[2] / "phonecli_android"
                / "app_maps" / "settings_android.yaml")
    device = MockDevice(ui_xml=SETTINGS_XML)
    llm = MockLLM(text_responses=[], vision_responses=[])
    agent = PhoneAgent(
        device, [AppMap(str(settings))], llm,
        config=AgentConfig(macro_enabled=True, include_ui_text=True),
        sleep=lambda _s: None,
    )
    skill = Skill.from_dict({
        "id": "map-skill",
        "title": "map",
        "status": "trial",
        "apps": ["com.android.settings"],
        "steps": [
            {"action": "map_op", "package": "com.android.settings",
             "op": "settings_network__amp__internet_internet_settings"},
            {"action": "finish", "text": "done"},
        ],
    })
    result = agent.run("map skill", skill=skill, skill_inputs={})
    assert result.ok
    assert result.reason == "skill"
    assert agent._skill_outcome == "ok"
    assert len(llm.calls) == 0


def test_agent_records_a_resolved_trace_from_a_vision_run():
    device = MockDevice(ui_xml=SETTINGS_XML)
    llm = MockLLM(
        text_responses=["NEED_VLM: x"],
        vision_responses=[
            'Action: tap_text("搜索")',
            'Action: type("蓝牙")',
            'Action: finish("done")',
        ],
    )
    agent = PhoneAgent(device, [], llm,
                       config=AgentConfig(macro_enabled=False, include_ui_text=True),
                       sleep=lambda _s: None)
    result = agent.run("在设置里搜索蓝牙")
    assert result.ok
    assert agent.trace[0]["action"] == "tap_text"
    assert agent.trace[0]["text"] == "搜索"
    assert agent.trace[0]["before"]["package"] == "com.android.settings"
    assert agent.trace[1]["action"] == "type"
    assert agent.trace[1]["field"] == "搜索"
    assert agent.trace[2]["action"] == "finish"

    skill = compile_skill(agent.trace, task="在设置里搜索蓝牙", answer=result.answer,
                          task_id="task123")
    assert skill.inputs == [{"name": "input1", "label": "搜索", "required": True}]


class _Device:
    def is_ready(self):
        return True


def test_skills_http_api_roundtrip(tmp_path):
    skills_dir = tmp_path / "skills"
    trace_dir = tmp_path / "traces"
    config = server.ServerConfig(
        device_factory=lambda: _Device(),
        llm_factory=lambda: None,
        skills_dir=str(skills_dir),
        trace_dir=str(trace_dir),
        known_apps={"设置": "com.android.settings"},
    )
    httpd = server.start_server(0, config)
    base = "http://127.0.0.1:%d" % httpd.server_address[1]
    try:
        assert requests.get(base + "/skills", timeout=5).json() == {"skills": []}
        assert requests.get(base + "/app-labels", timeout=5).json()["labels"][
            "com.android.settings"] == "设置"
        raw = compile_skill(_trace(), task="在设置里搜索蓝牙").to_dict()
        saved = requests.post(base + "/skills/save", json={"skill": raw}, timeout=5).json()["skill"]
        assert saved["status"] == "trial"
        listed = requests.get(base + "/skills", timeout=5).json()["skills"]
        assert [item["id"] for item in listed] == [saved["id"]]

        active = requests.post(base + "/skills/status",
                               json={"id": saved["id"], "status": "active"},
                               timeout=5).json()["skill"]
        assert active["status"] == "active"

        save_trace(str(trace_dir), "task123", task="在设置里搜索蓝牙",
                   answer="done", trace=_trace())
        stored = json.loads((trace_dir / "task123.json").read_text(encoding="utf-8"))
        assert "answer" not in stored
        draft = requests.post(base + "/skills/from-task",
                              json={"task_id": "task123"}, timeout=5).json()["skill"]
        assert draft["inputs"] == [{"name": "input1", "label": "搜索", "required": True}]
        discarded = requests.post(base + "/skills/discard",
                                  json={"task_id": "task123"}, timeout=5)
        assert discarded.status_code == 200
        expired = requests.post(base + "/skills/from-task",
                                json={"task_id": "task123"}, timeout=5)
        assert expired.status_code == 422

        malformed = requests.post(base + "/skills/save",
                                  json={"skill": {"trial": "bad"}}, timeout=5)
        assert malformed.status_code == 422

        # A skill's required input is checked before a task is started.
        missing = requests.post(base + "/task",
                                json={"text": "用技能", "skill_id": saved["id"]},
                                timeout=5)
        assert missing.status_code == 400
        assert "missing input" in missing.json()["error"]

        deleted = requests.post(base + "/skills/delete",
                                json={"id": saved["id"]}, timeout=5)
        assert deleted.status_code == 200
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_skills_http_api_refuses_without_a_directory():
    config = server.ServerConfig(device_factory=lambda: _Device(),
                                 llm_factory=lambda: None)
    httpd = server.start_server(0, config)
    base = "http://127.0.0.1:%d" % httpd.server_address[1]
    try:
        reply = requests.get(base + "/skills", timeout=5)
        assert reply.status_code == 503
        assert "disabled" in reply.json()["error"]
    finally:
        httpd.shutdown()
        httpd.server_close()
