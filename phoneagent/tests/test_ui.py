"""UIAutomator attributes must not confuse a long press with a tap."""

from __future__ import annotations

import pytest

from phoneagent.core.agent import AgentConfig, PhoneAgent
from phoneagent.core.llm import MockLLM
from phoneagent.core.macro import MacroExecutor
from phoneagent.core.ui import parse_nodes
from phoneagent.devices.mock import MockDevice
from phoneagent.probe import _first_tappable


@pytest.mark.parametrize(
    "attrs, expected",
    [
        ('clickable="false" long-clickable="true"', False),
        ('long-clickable="true" clickable="false"', False),
        ('long-clickable="true"', False),
        ('clickable="true" long-clickable="false"', True),
        ('long-clickable="true" clickable="true"', True),
    ],
)
def test_clickable_uses_the_exact_attribute(attrs, expected):
    nodes = parse_nodes(f'<node text="Label" bounds="[0,0][100,100]" {attrs} />')
    assert len(nodes) == 1
    assert nodes[0].clickable is expected


XML = (
    '<hierarchy>'
    '<node text="" clickable="false" long-clickable="true" bounds="[0,0][1000,1000]">'
    '<node text="" clickable="true" long-clickable="false" bounds="[20,80][220,180]">'
    '<node text="WLAN" clickable="false" long-clickable="false" '
    'bounds="[40,100][140,140]" />'
    '</node></node>'
    '</hierarchy>'
)


def test_macro_taps_the_clickable_row_instead_of_a_long_clickable_container():
    device = MockDevice(ui_xml=XML)
    result = MacroExecutor(device, sleep=lambda _: None).run(
        [{"action": "tap", "text": "WLAN", "x": 900, "y": 900}]
    )
    assert result.ok
    assert device.called("tap")[0][1] == (120, 130)


def test_probe_uses_the_clickable_row_instead_of_a_long_clickable_container():
    assert _first_tappable(XML) == ("WLAN", (120, 130))


def test_screenshot_marks_only_include_single_tap_targets():
    agent = PhoneAgent(MockDevice(), [], MockLLM(), config=AgentConfig())
    marks = agent._marks(XML)
    assert len(marks) == 1
    assert marks[0]["i"] == 1
    assert (marks[0]["l"], marks[0]["t"], marks[0]["r"], marks[0]["b"]) == (20, 80, 220, 180)
