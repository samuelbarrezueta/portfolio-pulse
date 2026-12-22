"""Tests for the citation checker used by S3 and S4."""
from __future__ import annotations

from portfolio_pulse.citations import check_citations, extract_ids, known_record_ids
from portfolio_pulse.data import load_all


def test_extract_ids_keeps_first_appearance_order_without_duplicates():
    text = "Order early [LL-0022]. Same at Atlas [LL-0001][LL-0022]; see R-0104 and PRG-EMB."
    assert extract_ids(text) == ["LL-0022", "LL-0001", "R-0104", "PRG-EMB"]


def test_extract_ids_ignores_lookalikes():
    assert extract_ids("LL-12, R-12345, PRG-AT, XLL-0001, CR-0001x") == []


def test_valid_when_every_id_exists_and_was_in_context():
    check = check_citations("A [LL-0001]. B [LL-0002].", {"LL-0001", "LL-0002", "LL-0003"},
                            context_ids={"LL-0001", "LL-0002"})
    assert check.valid
    assert check.cited == ("LL-0001", "LL-0002")


def test_invented_id_is_unknown():
    check = check_citations("A [LL-9999].", {"LL-0001"}, context_ids={"LL-0001"})
    assert not check.valid
    assert check.unknown == ("LL-9999",)


def test_real_id_outside_the_context_is_flagged():
    check = check_citations("A [LL-0003].", {"LL-0001", "LL-0003"}, context_ids={"LL-0001"})
    assert not check.valid
    assert check.outside_context == ("LL-0003",)
    assert check.unknown == ()


def test_text_without_citations_is_valid_but_cites_nothing():
    check = check_citations("No relevant lessons found.", {"LL-0001"}, context_ids=set())
    assert check.valid and check.cited == ()


def test_known_record_ids_cover_all_citable_tables():
    ids = known_record_ids(load_all())
    assert {"PRG-ATL", "R-0001", "CR-0001", "LL-0001"} <= ids
