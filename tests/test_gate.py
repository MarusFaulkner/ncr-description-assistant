"""Tests for the release gate (QP-101-based checks + citation agreement)."""

from ncr_assistant import gate
from ncr_assistant.classifier import CATEGORIES

GOOD_LEAK = "Oil weep at HV bushing #2 flange gasket, approx 1 drop per 10 min"


def test_every_category_has_a_defect_code():
    assert set(gate.CATEGORY_CODES) == set(CATEGORIES)


def test_complete_ncr_is_ready_with_agreeing_citation():
    g = gate.evaluate(GOOD_LEAK, component="HV bushing #2")
    assert g.ready
    assert g.defect_code == "LK"
    assert g.requirement_ref == "QP-104 Rev C §4.2"


def test_missing_component_needs_review():
    g = gate.evaluate(GOOD_LEAK, component="")
    assert not g.ready
    assert any("QP-101 §4.1" in r for r in g.reasons)


def test_speculation_is_held_with_qp101_reason():
    g = gate.evaluate("leak probably from bad gasket", component="gasket")
    assert not g.ready
    assert any("QP-101 §5.2" in r for r in g.reasons)


def test_unrecognized_defect_type_gets_unknown_reference_not_a_guess():
    g = gate.evaluate("Unit 7 status pending, see attached sheet, qty 1", component="unit 7")
    assert g.citation is None
    assert g.requirement_ref == gate.UNKNOWN_REF
    assert not g.ready


def test_released_citation_always_matches_defect_code():
    # A citation is only released when retrieval and the classifier agree.
    for text in (GOOD_LEAK, "Rust spots on cabinet door lower edge, qty 6",
                 "4 of 12 cover bolts loose on rear side"):
        g = gate.evaluate(text, component="x")
        if g.citation:
            allowed = gate.CATEGORY_CODES[g.category][1]
            assert g.citation.clause.section in allowed


def test_user_reference_must_be_a_real_criterion():
    g = gate.evaluate(GOOD_LEAK, component="bushing", requirement_ref="QP-104 §9.9")
    assert not g.ready
    assert any("not a QP-104 Rev C acceptance criterion" in r for r in g.reasons)


def test_user_reference_that_disagrees_with_defect_code_is_flagged():
    g = gate.evaluate(GOOD_LEAK, component="bushing", requirement_ref="QP-104 §4.1")
    assert not g.ready
    assert any("does not match defect code LK" in r for r in g.reasons)


def test_user_reference_that_agrees_is_accepted():
    g = gate.evaluate(GOOD_LEAK, component="bushing", requirement_ref="QP-104 Rev C §4.2")
    assert g.ready
    assert g.requirement_ref == "QP-104 Rev C §4.2"


def test_extent_accepts_rate_count_and_identified_item():
    for text in ("Oil weep at flange, 1 drop per 10 min",
                 "Nameplate serial illegible, last 3 digits worn off",
                 "Stripped thread on bushing mounting stud #5"):
        assert gate.has_extent(gate.check_description(text)), text
    assert not gate.has_extent(gate.check_description("bolts loose on cover"))


def test_test_results_are_outside_visual_scope():
    # Run 1 NCR-016 and Test Set B cases: meter and test results are not
    # visual criteria, so nothing from QP-104 may be cited.
    for text in ("Meter reads 2 ohms across the bonding connection",
                 "Winding resistance on phase B exceeds the specified acceptance limit",
                 "BCT polarity test results do not match the electrical test specification"):
        g = gate.evaluate(text, component="x")
        assert g.citation is None and g.requirement_ref == gate.UNKNOWN_REF, text
        assert any("visual inspection only" in r for r in g.reasons)


def test_visual_dimension_with_measured_value_is_still_in_scope():
    g = gate.evaluate("Lifting lug hole diameter measured 41.2 mm, drawing max 40.5 mm",
                      component="lifting lug")
    assert g.requirement_ref == "QP-104 Rev C §4.6"


def test_sw_ncr_003_coating_citation_withheld_on_porcelain():
    # SW-NCR-003: scratches on bushing porcelain cited §4.1 Coating and paint.
    g = gate.evaluate("scratches on porcelain", component="HV bushing #2")
    assert g.citation is None
    assert g.requirement_ref == gate.UNKNOWN_REF
    assert g.related_guidance == "QP-104 Rev C §4.7"
    assert any("porcelain" in r and "related guidance only" in r for r in g.reasons)
    assert not g.ready


def test_coating_citation_still_released_on_painted_surfaces():
    g = gate.evaluate("Tank front panel paint blistered, 4 places, each approx 10 mm",
                      component="Tank front panel")
    assert g.requirement_ref == "QP-104 Rev C §4.1"
    assert g.related_guidance is None


# --- Component-aware eligibility ---------------------------------------------

def test_component_guides_but_does_not_dictate():
    # A bushing can have a fastener defect: §4.4, not the bushing clause §4.7.
    g = gate.evaluate("2 of 6 mounting bolts loose on rear side of flange", component="HV bushing #1")
    assert g.requirement_ref == "QP-104 Rev C §4.4"


def test_specific_clause_preferred_over_general():
    # Missing bolts fit §4.4 (fasteners) and §4.11 (completeness); §4.4 governs.
    names = [p.section for p in gate.eligible_profiles("Cover", "2 cover bolts missing on rear edge")]
    assert names == ["4.4"]


def test_condition_must_be_in_description_not_component():
    # A component named "Gasket" alone does not make a dimensional finding a gasket defect.
    assert all(p.section != "4.3" for p in gate.eligible_profiles(
        "Gasket", "Flange spacing 3 mm over drawing tolerance"))


def test_every_profile_points_to_a_real_criterion():
    sections = {c.section for c in gate.load_clauses()
                if c.doc_id == "QP-104" and c.section.startswith(("4.", "5."))}
    assert {p.section for p in gate.PROFILES} == sections


# --- Revision 2 -----------------------------------------------------------------

FIN = "Radiator fin is bent 3 inches and has a 4mm dent."


def test_sw_ncr_004_shipping_clause_needs_stage_context():
    g = gate.evaluate(FIN, component="Radiator")
    assert g.citation is None
    assert g.requirement_ref == gate.UNKNOWN_REF
    assert g.related_guidance == "QP-104 Rev C §5.1"
    assert any("applies only at crating, shipment, transit or receipt" in r for r in g.reasons)
    assert not g.ready


def test_shipping_clause_released_when_stage_is_stated():
    g = gate.evaluate("Radiator #2 outer fin dented 4 mm, found on receipt at site",
                      component="Radiator #2")
    assert g.requirement_ref == "QP-104 Rev C §5.1"


def test_sw_ncr_005_repeated_feature_is_not_a_location():
    r = gate.check_description(FIN)
    assert not r.has_location
    assert any("Say which one" in f for f in r.feedback)
    g = gate.evaluate(FIN, component="Radiator")
    assert any("Location not stated" in x for x in g.reasons)


def test_repeated_feature_with_position_is_a_location():
    for text in ("Radiator #2, outer fin, third row from top, bent approximately 3 inches "
                 "with a 4 mm dent.",
                 "4 of 12 cover bolts loose on rear side",
                 "Bolt 5 stripped thread",
                 "HV bushing skirt chipped, 6 mm"):
        assert gate.check_description(text).has_location, text


def test_single_feature_still_counts_as_location():
    assert gate.check_description("Tank cover paint blistered 4 places").has_location
