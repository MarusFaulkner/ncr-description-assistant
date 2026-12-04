"""Release gate: decide whether an NCR is ready to submit or needs review.

The retrieval step can always find *some* clause that shares a word with a
description, so on its own it never says "I don't know" (validation run 1:
0 of 6 out-of-scope NCRs abstained). The gate adds deterministic checks on
top, following QP-101 Rev B (fictional):

1. The description must be observation-only and complete (QP-101 §4, §5).
2. The component must be named (QP-101 §4.1).
3. Citations are component-aware. Each QP-104 criterion has a profile
   (data/controlled_docs/criteria_profiles.json): what it governs, the
   conditions it lists, and materials it does not apply to. A criterion is
   eligible only when all three fit this NCR; retrieval scores only rank
   eligible criteria. No eligible criterion, or a tie, gives "Unknown —
   needs review" (QP-101 §7.2), with related guidance where the component
   has its own clause. This replaced an earlier rule that required the
   keyword classifier and retrieval to agree; both are word-based, so they
   agreed on the same wrong word (Test Set B) and on SW-NCR-003.

Any failed check routes the NCR to inspector review with the reasons listed.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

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


# Component-aware citation eligibility (replaces the SW-NCR-003 patch).
# Each QP-104 criterion has a profile in data/controlled_docs/criteria_profiles.json:
# what it governs (subject), the conditions it lists, and materials it does not
# apply to. A criterion is eligible only if its subject appears in the component
# or description, one of its conditions appears in the description, and no
# excluded material appears. Retrieval scores only rank eligible criteria.
PROFILES_PATH = Path(__file__).resolve().parent.parent / "data" / "controlled_docs" / "criteria_profiles.json"
UNIVERSAL = ".*"


@dataclass(frozen=True)
class Profile:
    section: str
    subject: tuple[str, ...]
    conditions: tuple[str, ...]
    exclude: tuple[str, ...]
    context: tuple[str, ...] = ()  # SW-NCR-004: required stage words (§5 clauses)

    @property
    def universal(self) -> bool:
        return UNIVERSAL in self.subject


def _alt(terms: tuple[str, ...]) -> re.Pattern | None:
    return re.compile(r"\b(?:" + "|".join(terms) + ")") if terms else None


def load_profiles(path: Path = PROFILES_PATH) -> list[Profile]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return [Profile(p["section"], tuple(p["subject"]), tuple(p["conditions"]),
                    tuple(p["exclude"]), tuple(p.get("context", ())))
            for p in data["profiles"]]


PROFILES = load_profiles()
_PATTERNS = {p.section: (None if p.universal else _alt(p.subject), _alt(p.conditions),
                         _alt(p.exclude)) for p in PROFILES}
_CONTEXT = {p.section: _alt(p.context) for p in PROFILES}


def context_ok(p: Profile, text: str) -> bool:
    ctx = _CONTEXT[p.section]
    return ctx is None or bool(ctx.search(text))


def missing_context(component: str, description: str) -> list[Profile]:
    """Profiles that fit subject, condition and material, but not the stage."""
    desc = description.lower()
    both = f"{component} {description}".lower()
    out = []
    for p in PROFILES:
        _, cond, excl = _PATTERNS[p.section]
        if (subject_matches(p, both) and cond and cond.search(desc)
                and not (excl and excl.search(both)) and not context_ok(p, both)):
            out.append(p)
    return out


def subject_matches(p: Profile, text: str) -> bool:
    subj = _PATTERNS[p.section][0]
    return p.universal or bool(subj and subj.search(text))


def eligible_profiles(component: str, description: str) -> list[Profile]:
    """Criteria whose subject, condition, and material all fit this NCR.

    A clause about a specific subject (bolts, gaskets, bushings) is preferred
    over a general clause (dimensions, completeness, handling) when both fit,
    the usual rule that the specific requirement governs.
    """
    desc = description.lower()
    both = f"{component} {description}".lower()
    out = []
    for p in PROFILES:
        _, cond, excl = _PATTERNS[p.section]
        if not subject_matches(p, both):
            continue
        if not (cond and cond.search(desc)):
            continue
        if excl and excl.search(both):
            continue
        if not context_ok(p, both):
            continue
        out.append(p)
    specific = [p for p in out if not p.universal]
    return specific or out


def _subject_hits(p: Profile, text: str) -> int:
    return sum(1 for t in p.subject if re.search(r"\b(?:" + t + ")", text))


def excluded_by_material(component: str, description: str) -> list[tuple[str, str]]:
    """Criteria that fit the condition but not the material: [(section, material)]."""
    desc = description.lower()
    both = f"{component} {description}".lower()
    out = []
    for p in PROFILES:
        _, cond, excl = _PATTERNS[p.section]
        if cond and cond.search(desc) and excl:
            m = excl.search(both)
            if m:
                out.append((p.section, m.group(0)))
    return out


def related_profile(component: str, description: str) -> Profile | None:
    """The specific criterion most about this component, offered as guidance only.

    Must match the component itself; ranked by how many of its subject terms
    appear in the component and description (bushing + porcelain -> §4.7).
    """
    comp = component.lower()
    both = f"{component} {description}".lower()
    best, best_hits = None, 0
    for p in PROFILES:
        excl = _PATTERNS[p.section][2]
        if p.universal or not subject_matches(p, comp) or (excl and excl.search(both)):
            continue
        hits = _subject_hits(p, both)
        if hits > best_hits:
            best, best_hits = p, hits
    return best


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
        scope_terms = outside_visual_scope(description)
        if scope_terms:
            reasons.append(
                f"Describes a test or measurement result ({', '.join(dict.fromkeys(scope_terms))}); "
                "QP-104 Rev C covers visual inspection only (§1). Requirement "
                "reference set to 'Unknown — needs review' (QP-101 §7.2)."
            )
        else:
            eligible = eligible_profiles(component, description)
            scores = {c.clause.section: c for c in
                      find_citations(description, k=len(criteria), min_score=0.0)}
            ranked_el = sorted(eligible, key=lambda p: (
                -(scores[p.section].score if p.section in scores else 0.0), p.section))
            top = ranked_el[0] if ranked_el else None
            top_s = scores[top.section].score if top and top.section in scores else 0.0
            second_s = (scores[ranked_el[1].section].score
                        if len(ranked_el) > 1 and ranked_el[1].section in scores else 0.0)
            if not eligible:
                stage_blocked = missing_context(component, description)
                rel = stage_blocked[0] if stage_blocked else related_profile(component, description)
                ruled_out = excluded_by_material(component, description)
                notes = [f"§{sec} {criteria[sec].title} does not apply to {mat}"
                         for sec, mat in ruled_out]
                notes += [f"§{p.section} applies only at crating, shipment, transit or "
                          "receipt, and no inspection stage is stated" for p in stage_blocked]
                why = "" if not notes else " (" + "; ".join(notes) + ")"
                if rel:
                    related = criteria[rel.section].citation
                    reasons.append(
                        f"No QP-104 criterion covers this condition on this component{why}. {related} "
                        "is related guidance only; no acceptance criterion confirmed. Requirement "
                        "reference set to 'Unknown — needs review' (QP-101 §7.2)."
                    )
                else:
                    reasons.append(
                        "No QP-104 criterion matches both the component and the observed "
                        f"condition{why}. Requirement reference set to 'Unknown — needs review' "
                        "(QP-101 §7.2)."
                    )
            elif len(ranked_el) > 1 and top_s <= second_s:
                secs = " and ".join(f"§{p.section}" for p in ranked_el[:2])
                reasons.append(
                    f"Ambiguous: {secs} both fit equally. Requirement reference set to "
                    "'Unknown — needs review' (QP-101 §7.2)."
                )
            else:
                c = criteria[top.section]
                found = scores.get(top.section)
                citation = Citation(c, found.score if found else 0.0, found.via_code if found else None)
                ref = c.citation

    status = READY if not reasons else REVIEW
    return GateResult(status, ref, code, category, citation, report, reasons,
                      related_guidance=related)
