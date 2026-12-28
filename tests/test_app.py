"""Smoke tests for the S5 app: it renders, and live AI stays off without the right password.

No Claude call is made: the buttons that would call Claude are never pressed.
"""
from pathlib import Path

import pytest

AppTest = pytest.importorskip("streamlit.testing.v1").AppTest
APP = str(Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py")


def run_app(password: str | None = None, secrets: bool = True):
    at = AppTest.from_file(APP, default_timeout=180)
    if secrets:
        at.secrets["APP_PASSWORD"] = "test-password"
        at.secrets["ANTHROPIC_API_KEY"] = "sk-ant-not-a-real-key"
    at.run()
    if password is not None:
        at.sidebar.text_input(key="password").input(password).run()
    return at


def live_buttons(at) -> list[str]:
    return [b.label for b in at.button if "Claude" in b.label]


def test_app_renders_metrics_without_errors():
    at = run_app()
    assert not at.exception
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Programmes late"] == "6 of 6"
    assert metrics["Cost burn ratio"] == "1.06"


@pytest.mark.parametrize("password, secrets", [(None, True), ("wrong", True),
                                               ("test-password", False)])
def test_live_ai_stays_off(password, secrets):
    at = run_app(password, secrets)
    assert not at.exception
    assert live_buttons(at) == []


def test_live_ai_turns_on_with_the_right_password():
    at = run_app("test-password")
    assert live_buttons(at) == ["Ask Claude", "Generate with Claude"]
