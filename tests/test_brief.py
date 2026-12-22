"""Tests for S4 steering brief: fact sheets, the checker and the retry, all offline."""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from portfolio_pulse.brief import (
    check_brief,
    numbers_in,
    portfolio_context,
    programme_context,
    sentences,
    write_brief,
)
from portfolio_pulse.citations import known_record_ids
from portfolio_pulse.data import load_all

GOOD = """## Status
Atlas is Amber and its end date is 75 days late [PRG-ATL].
The cost burn ratio is 1.10 against a budget of 4,200 kEUR [PRG-ATL].

## Top risks
- R-0021 scores 16 and threatens QG3 on 2027-03-15 [R-0021].

## Decisions needed
- Will the committee decide CR-0003, pending for 417 days [CR-0003]?

## Relevant lessons
- Book test lab slots early, as Atlas learned [PRG-ATL].
"""


@pytest.fixture(scope="module")
def data():
    return load_all()


@pytest.fixture(scope="module")
def atlas(data):
    return programme_context(data, "PRG-ATL")


@pytest.fixture(scope="module")
def known(data):
    return known_record_ids(data)


class FakeClient:
    def __init__(self, *texts):
        self.texts = list(texts)
        self.sent = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.sent.append(kwargs)
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=self.texts.pop(0))],
                               stop_reason="end_turn",
                               usage=SimpleNamespace(input_tokens=2000, output_tokens=400))


# --- fact sheets -------------------------------------------------------------------

def test_atlas_decisions_come_from_the_data(atlas):
    kinds = [d["kind"] for d in atlas["decisions_needed"]]
    assert kinds[0] == "approve_mitigation"
    change_ids = [d["record_ids"][0] for d in atlas["decisions_needed"]
                  if d["kind"] == "decide_change_request"]
    assert change_ids == ["CR-0003", "CR-0006", "CR-0005", "CR-0004"]  # oldest first
    assert "pending for 417 days" in atlas["decisions_needed"][1]["facts"]


def test_ember_must_confirm_its_green_status(data):
    ember = programme_context(data, "PRG-EMB")
    first = ember["decisions_needed"][0]
    assert first["kind"] == "confirm_status"
    assert first["record_ids"] == ["PRG-EMB", "R-0095", "R-0096"]


def test_fact_sheet_numbers_are_pre_rounded(atlas):
    assert atlas["cost"]["cost_burn_ratio"] == "1.10"
    assert atlas["programme"]["end_slip_days"] == 75
    assert atlas["programme"]["days_to_next_gate"] == 104


def test_fact_sheets_only_hold_real_record_ids(data, known):
    from portfolio_pulse.citations import extract_ids

    for ctx in [portfolio_context(data), programme_context(data, "PRG-CIR")]:
        assert set(extract_ids(json.dumps(ctx))) <= known


def test_finished_programme_has_no_next_gate(data):
    cirrus = programme_context(data, "PRG-CIR")
    assert "next_gate" not in cirrus["programme"]


# --- checker ------------------------------------------------------------------------

def test_numbers_ignore_ids_gates_dates_and_thousand_separators():
    assert numbers_in("R-0021 hits QG3 on 2027-03-15: 4,200 kEUR, 1.10 and 57%") == {
        4200.0, 1.1, 57.0}


def test_sentences_join_trailing_citations_and_skip_headings():
    assert sentences("## Status\nLate. [PRG-ATL]\n- Risk high [R-0001].") == [
        "Late. [PRG-ATL]", "Risk high [R-0001]."]


def test_good_brief_passes(atlas, known):
    check = check_brief(GOOD, atlas, known)
    assert check.valid, check.problems()
    assert check.cited_ids == ["PRG-ATL", "R-0021", "CR-0003"]


def test_invented_number_is_rejected(atlas, known):
    check = check_brief(GOOD.replace("75 days late", "80 days late"), atlas, known)
    assert check.numbers_not_in_context == ["80"]


def test_invented_date_is_rejected(atlas, known):
    check = check_brief(GOOD.replace("2027-03-15", "2027-04-01"), atlas, known)
    assert check.dates_not_in_context == ["2027-04-01"]


def test_uncited_sentence_is_rejected(atlas, known):
    check = check_brief(GOOD + "\nThe team is confident.\n", atlas, known)
    assert check.uncited_sentences == ["The team is confident."]


def test_real_id_outside_the_fact_sheet_is_rejected(atlas, known):
    check = check_brief(GOOD.replace("[CR-0003]?", "[CR-0029]?"), atlas, known)
    assert check.ids_not_in_context == ["CR-0029"]


def test_unknown_id_and_missing_section_are_rejected(atlas, known):
    text = GOOD.replace("[R-0021]", "[R-9999]").replace("## Relevant lessons", "## Lessons")
    check = check_brief(text, atlas, known)
    assert check.unknown_ids == ["R-9999"]
    assert check.missing_sections == ["Relevant lessons"]
    assert not check.valid and len(check.problems()) >= 2


# --- generation with retry ------------------------------------------------------------

def test_valid_first_draft_is_accepted(atlas, known):
    client = FakeClient(GOOD)
    brief = write_brief(atlas, known, "Steering brief: Atlas (PRG-ATL)", client)
    assert brief.accepted and brief.attempts == 1
    assert client.sent[0]["model"] == "claude-opus-5-6"
    md = brief.markdown()
    assert md.startswith("# Steering brief: Atlas (PRG-ATL)")
    assert "Accepted on draft 1" in md


def test_bad_first_draft_gets_problems_back_and_a_retry(atlas, known):
    client = FakeClient(GOOD.replace("75 days", "80 days"), GOOD)
    brief = write_brief(atlas, known, "t", client)
    assert brief.accepted and brief.attempts == 2
    feedback = client.sent[1]["messages"][-1]["content"]
    assert "Number not in the fact sheet: 80" in feedback
    assert brief.usage == {"input_tokens": 4000, "output_tokens": 800}


def test_two_bad_drafts_reject_the_brief(atlas, known):
    bad = GOOD.replace("75 days", "80 days")
    brief = write_brief(atlas, known, "Steering brief: Atlas", FakeClient(bad, bad))
    assert not brief.accepted and brief.attempts == 2
    md = brief.markdown()
    assert "rejected after 2 drafts" in md and "Number not in the fact sheet: 80" in md
    assert "75 days late" not in md  # a rejected brief is never shown
