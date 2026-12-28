"""Smoke tests for the S5 app: every page renders, and live AI stays off without the password.

No Claude call is made: the buttons that would call Claude are never pressed.
"""
from pathlib import Path

import pytest

AppTest = pytest.importorskip("streamlit.testing.v1").AppTest
APP = str(Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py")
PAGES = ["views/overview.py", "views/programme.py", "views/risks.py",
         "views/lessons.py", "views/brief.py"]


def run_app(password: str | None = None, secrets: bool = True, page: str | None = None):
    at = AppTest.from_file(APP, default_timeout=180)
    if secrets:
        at.secrets["APP_PASSWORD"] = "test-password"
        at.secrets["ANTHROPIC_API_KEY"] = "sk-ant-not-a-real-key"
    at.run()
    if password is not None:
        at.sidebar.text_input(key="password").input(password).run()
    if page:
        at.switch_page(page).run()
    return at


def live_buttons(at) -> list[str]:
    return [b.label for b in at.button if "Claude" in b.label]


def test_overview_shows_the_headline_numbers():
    at = run_app()
    assert not at.exception
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Programmes late"] == "6 of 6"
    assert metrics["Spend vs plan"] == "+6%"
    assert metrics["High risks open"] == "12"
    assert metrics["Items needing attention"] == "20"


@pytest.mark.parametrize("page", PAGES)
def test_every_page_renders(page):
    at = run_app(page=page)
    assert not at.exception, [e.value for e in at.exception]


def test_risk_card_opens_from_session_state():
    at = AppTest.from_file(APP, default_timeout=180)
    at.session_state["risk"] = "R-0104"
    at.run()
    at.switch_page("views/risks.py").run()
    assert not at.exception
    assert any("R-0104" in m.value for m in at.markdown)
    assert any("Not reviewed" in m.value for m in at.markdown)


@pytest.mark.parametrize("page", ["views/lessons.py", "views/brief.py"])
@pytest.mark.parametrize("password, secrets", [(None, True), ("wrong", True),
                                               ("test-password", False)])
def test_live_ai_stays_off(page, password, secrets):
    at = run_app(password, secrets, page)
    assert not at.exception
    assert live_buttons(at) == []


@pytest.mark.parametrize("page, label", [("views/lessons.py", "Ask Claude"),
                                         ("views/brief.py", "Generate with Claude")])
def test_live_ai_turns_on_with_the_right_password(page, label):
    at = run_app("test-password", page=page)
    assert live_buttons(at) == [label]


def test_shared_link_opens_the_risk():
    at = AppTest.from_file(APP, default_timeout=180)
    at.query_params["risk"] = "R-0104"
    at.run()
    at.switch_page("views/risks.py")
    at.query_params["risk"] = "R-0104"
    at.run()
    assert not at.exception
    assert any("R-0104 · " in m.value for m in at.markdown)


def test_tour_starts_on_the_programme_whose_report_contradicts_its_risks():
    at = run_app()
    next(b for b in at.button if b.label == "Start the tour").click().run()
    assert not at.exception
    assert any("Step 1 of 3" in m.value and "Ember reported Green" in m.value
               for m in at.markdown)


def test_stored_vectors_cover_every_text_the_app_embeds():
    """Fails when the dataset changed and scripts/build_embeddings.py was not run again."""
    import sys
    sys.path.insert(0, str(Path(APP).parent))
    from portfolio_pulse.data import load_all
    from portfolio_pulse.lessons_rag import StoredEmbedder, lesson_document, load_lessons
    from ui import risk_query

    stored = StoredEmbedder(fallback=lambda: pytest.fail("the model should not load"))
    texts = [lesson_document(l) for l in load_lessons()]
    texts += [risk_query(r.title, r.mitigation) for r in load_all()["risks"].itertuples()]
    assert all(t in stored._store for t in texts)
