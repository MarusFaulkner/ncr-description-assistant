"""Release gate: decide whether an NCR is ready to submit or needs review.

The retrieval step can always find *some* clause that shares a word with a
description, so on its own it never says "I don't know" (validation run 1:
0 of 6 out-of-scope NCRs abstained). The gate adds deterministic checks on
top, following QP-101 Rev B (fictional):

1. The description must be observation-only and complete (QP-101 §4, §5).
2. The component must be named (QP-101 §4.1).
3. A citation is released only when two signals agree: the defect category
   from the keyword classifier, and the clause found by retrieval. Both are
   word-based, so they are NOT independent (Test Set B: they agreed on the
   same wrong word in 7 of 20 cases). The category's QL-200 code must point to the cited QP-104
   section. If they disagree, or either is missing, the requirement
   reference becomes "Unknown — needs review" (QP-101 §7.2) rather than
   a guess.

Any failed check routes the NCR to inspector review with the reasons listed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .classifier import keyword_classify
from .retrieval import Citation, Clause, code_of, code_targets, find_citations, load_clauses
from .rules import DescriptionReport, check_description

# QP-101 §4.4 accepts a measured value, a count, or a rate. The rules module
# detects values with units, counts, and rates (MEASUREMENT_PATTERN); these add
# the forms it does not.
EXTENT_PATTERNS = (
    # a count of things: "3 digits", "4 places"
    re.compile(r"\b\d+\s+(?!mm\b|cm\b|in\b|ft\b|deg\b)[a-z]+s\b"),
    # one specific identified item is a count of one: "stud #5", "item 14"
    re.compile(r"#\d+|\bitem\s*#?\d+|\bpos(ition)?\.?\s*#?\d+"),
)


# QP-104 Rev C §1 covers VISUAL inspection. A description of a test or meter
# result is outside its scope, so no QP-104 clause may be cited for it.
# Terms come from the document's scope and from failures in validation run 1
# and Test Set B (resistance, polarity, dielectric, pressure/functional tests).
TEST_RESULT_PATTERNS = (
    re.compile(r"\btest(s|ed|ing)?\b"),
    re.compile(r"\bresistance\b"),
    re.compile(r"\bpolarity\b"),
    re.compile(r"\bdielectric\b"),
    re.compile(r"\bcontinuity\b"),
    re.compile(r"\blab(oratory)?\b"),
    re.compile(r"\bmegger\b"),
    re.compile(r"\bmeter\b"),
)


def outside_visual_scope(text: str) -> list[str]:
    """Return the test/measurement terms that put a description outside QP-104."""
    lower = text.lower()
    return [m.group(0) for p in TEST_RESULT_PATTERNS for m in p.finditer(lower)]


# SW-NCR-003: "scratches on porcelain" on an HV bushing cited QP-104 §4.1
# Coating and paint. §4.1 applies to coated surfaces; QP-104 §4.7 is the
# criterion for porcelain or composite bushing surfaces, and it does not list
# scratches. A coating citation on a non-coated material is withheld, and the
# component's own criterion is shown as related guidance, not as a violation.
COATING_SECTION = "4.1"
NON_COATED = (
    # (pattern on component + description, related criterion, material named)
    (re.compile(r"\bporcelain\b|\bcomposite\b"), "4.7", "porcelain or composite"),
)


def material_conflict(section: str, component: str, description: str) -> tuple[str, str] | None:
    """Return (related section, material) if a coating clause is cited on a non-coated material."""
    if section != COATING_SECTION:
        return None
    text = f"{component} {description}".lower()
    for pattern, related, material in NON_COATED:
        if pattern.search(text):
            return related, material
    return None


def has_extent(report: DescriptionReport) -> bool:
    text = report.text.lower()
    return report.has_measurement or any(p.search(text) for p in EXTENT_PATTERNS)


READY = "Ready to submit"
REVIEW = "Needs inspector review"
UNKNOWN_REF = "Unknown — needs review"


def _code_map() -> dict[str, tuple[str, list[str]]]:
    """Classifier category name -> (QL-200 code, QP-104 sections it points to)."""
    out: dict[str, tuple[str, list[str]]] = {}
    for c in load_clauses():
        if c.doc_id == "QL-200" and c.section.startswith("3."):
            name = c.title.split("—", 1)[1].strip()  # "LK — Leak" -> "Leak"
            out[name] = (code_of(c), code_targets(c))
    return out


CATEGORY_CODES = _code_map()


def _criteria() -> dict[str, Clause]:
    return {c.section: c for c in load_clauses()
            if c.doc_id == "QP-104" and c.section.startswith(("4.", "5."))}


def parse_requirement_ref(ref: str) -> str | None:
    """'QP-104 §4.2', 'qp-104 4.2', '§4.2' -> '4.2'; anything else -> None."""
    m = re.search(r"(?:qp-?104\s*(?:rev\s*\w+\s*)?)?§?\s*(\d+\.\d+)", ref.lower())
    return m.group(1) if m else None


@dataclass
class GateResult:
    status: str                      # READY or REVIEW
    requirement_ref: str             # e.g. "QP-104 Rev C §4.2" or UNKNOWN_REF
    defect_code: str | None          # e.g. "LK"
    category: str | None
    citation: Citation | None        # the released citation, if any
    report: DescriptionReport
    reasons: list[str] = field(default_factory=list)
    related_guidance: str | None = None  # e.g. "QP-104 Rev C §4.7": NOT a confirmed violation

    @property
    def ready(self) -> bool:
        return self.status == READY


def evaluate(description: str, component: str = "",
             requirement_ref: str = "") -> GateResult:
    """Run every check and return the release decision with reasons."""
    report = check_description(description)
    reasons: list[str] = []

    # 1. Description content (QP-101 §4.2–4.4, §5)
    if report.cause_speculation:
        reasons.append("Speculates about cause (QP-101 §5.2). Record only what was observed.")
    if not report.has_condition:
        reasons.append("No observable condition stated (QP-101 §4.3).")
    if not report.has_location:
        reasons.append("Location not stated (QP-101 §4.2).")
    if not has_extent(report):
        reasons.append("Quantity or extent not stated (QP-101 §4.4).")
    if report.grade != "Actionable" and not reasons:
        reasons.append(f"Description graded {report.grade} (QP-101 §5).")

    # 2. Component (QP-101 §4.1)
    if not component.strip():
        reasons.append("Component not named (QP-101 §4.1).")

    # 3. Requirement reference (QP-101 §4.5, §7.2)
    ranked = keyword_classify(description)
    category = next(iter(ranked), None)
    code, allowed = CATEGORY_CODES.get(category, (None, [])) if category else (None, [])
    criteria = _criteria()
    citation: Citation | None = None
    ref = UNKNOWN_REF
    related: str | None = None

    if requirement_ref.strip():
        sec = parse_requirement_ref(requirement_ref)
        if sec in criteria:
            ref = criteria[sec].citation
            if allowed and sec not in allowed:
                reasons.append(
                    f"Cited {ref} does not match defect code {code} "
                    f"(expected §{' or §'.join(allowed)}). Confirm the reference."
                )
        else:
            reasons.append(
                f"Requirement reference '{requirement_ref.strip()}' is not a "
                "QP-104 Rev C acceptance criterion (QP-101 §4.5)."
            )
    else:
        found = find_citations(description)
        agreed = [c for c in found if c.clause.section in allowed]
        scope_terms = outside_visual_scope(description)
        if scope_terms:
            reasons.append(
                f"Describes a test or measurement result ({', '.join(dict.fromkeys(scope_terms))}); "
                "QP-104 Rev C covers visual inspection only (§1). Requirement "
                "reference set to 'Unknown — needs review' (QP-101 §7.2)."
            )
        elif not category:
            reasons.append(
                "Defect type not recognized, so no requirement can be cited. "
                "Requirement reference set to 'Unknown — needs review' (QP-101 §7.2)."
            )
        elif not agreed:
            reasons.append(
                f"No controlled source agrees with defect code {code}. "
                "Requirement reference set to 'Unknown — needs review' (QP-101 §7.2)."
            )
        else:
            conflict = material_conflict(agreed[0].clause.section, component, description)
            if conflict:
                rel_sec, material = conflict
                related = criteria[rel_sec].citation
                reasons.append(
                    f"Defect code {code} points to §{COATING_SECTION} Coating and paint, but the "
                    f"surface is {material}. {related} is related guidance only; no acceptance "
                    "criterion confirmed. Requirement reference set to 'Unknown — needs review' "
                    "(QP-101 §7.2)."
                )
            else:
                citation = agreed[0]
                ref = citation.clause.citation

    status = READY if not reasons else REVIEW
    return GateResult(status, ref, code, category, citation, report, reasons,
                      related_guidance=related)
