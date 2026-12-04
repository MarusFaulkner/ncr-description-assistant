"""Tests for controlled-document parsing and requirement citations."""

from ncr_assistant import retrieval as r


def test_documents_parse_with_revisions():
    clauses = r.load_clauses()
    docs = {(c.doc_id, c.revision) for c in clauses}
    assert docs == {("QP-101", "B"), ("QP-104", "C"), ("QL-200", "A")}
    # The "fictional document" banner is never indexed as a clause.
    assert not any("FICTIONAL" in c.text for c in clauses)


def test_clause_titles_and_citation_format():
    by_cite = {c.citation: c for c in r.load_clauses()}
    assert by_cite["QP-104 Rev C §4.2"].title == "Oil leaks"
    assert by_cite["QL-200 Rev A §3.1"].title == "LK — Leak"


def test_only_acceptance_criteria_are_cited():
    for text in ("leak probably from bad gasket", "paint bad",
                 "Oil weep at HV bushing #2 flange gasket"):
        for cit in r.find_citations(text):
            assert cit.clause.doc_id == "QP-104"
            assert cit.clause.section.startswith(("4.", "5."))


def test_leak_cites_oil_leak_criterion():
    top = r.find_citations("Oil weep at HV bushing #2 flange gasket, 1 drop per 10 min")[0]
    assert top.clause.section == "4.2"


def test_defect_code_synonym_routes_to_criterion():
    # "flatness" appears only in QL-200 code DM, which points to QP-104 §4.6.
    top = r.find_citations("cover flatness out of tolerance")[0]
    assert top.clause.section == "4.6"
    assert top.via_code == "DM"


def test_no_source_instead_of_a_guess():
    assert r.find_citations("lunch order for second shift") == []
    assert r.find_citations("") == []


def test_code_targets_handles_two_sections():
    el = next(c for c in r.load_clauses() if c.citation == "QL-200 Rev A §3.5")
    assert r.code_targets(el) == ["4.7", "4.8"]
