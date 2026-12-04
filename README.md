---
title: NCR Description Assistant
emoji: 🔍
colorFrom: indigo
colorTo: gray
sdk: gradio
sdk_version: 6.32.0
app_file: app.py
pinned: false
license: mit
short_description: Check NCRs against controlled documents, with citations
---

# NCR Description Assistant

A small tool that checks a nonconformance (NCR) defect description before it is
submitted, and suggests a defect category.

**The principle it enforces:** the person who finds a defect records what they
*observed* (what, where, how much) and leaves root cause to the
investigation. Vague descriptions ("paint bad") and guesses at cause ("probably
from shipping") slow down disposition and corrupt defect data.

| Input | Score | Why |
|---|---|---|
| `bushing leaking` | ❌ Rewrite | No location, no extent |
| `leak probably from bad gasket` | ❌ Rewrite | Guesses the cause |
| `Oil weep at HV bushing #2 flange gasket, approx 1 drop per 10 min` | ✅ Actionable | Condition, location, rate |

## How it works

**1. Rule-based description check** (`ncr_assistant/rules.py`): transparent and
explainable by design, so an inspector can see exactly why a description scored
the way it did.

| Rule | Points |
|---|---|
| States an observable condition (leak, crack, missing, out of tolerance…) | +30 |
| States where (feature, side, phase, position/item number) | +25 |
| States how much (value with units, or a count) | +25 |
| Reasonable length (4–30 words) | +20 |
| Vague wording with no observable condition | −20 |
| Speculates about cause (because, probably, due to…) | −25 |

Grades: **Actionable** ≥ 75 · **Needs detail** 50–74 · **Rewrite** < 50

**2. Defect category suggestion** (`ncr_assistant/classifier.py`)
- *Keyword* (default): offline, instant, no dependencies.
- *Zero-shot* (optional checkbox): [`facebook/bart-large-mnli`](https://huggingface.co/facebook/bart-large-mnli)
  classifies against the category names with no training data.

## Results, reported honestly

| Dataset | Rows | Category accuracy (keyword) | Quality agreement |
|---|---|---|---|
| Tuning set (`synthetic_ncr_descriptions.csv`) | 38 | 100% | 100% |
| **Held-out set** (`holdout_ncr_descriptions.csv`) | 12 | **50%** | **67%** |

The tuning-set score is inflated by construction: the keyword lists and rules
were adjusted against it. The **held-out set was written separately and scored
once, without tuning**. It's the real number. Keyword matching breaks on
wording it hasn't seen ("oil film" instead of "leak", "primer showing through"
instead of "scratch"). That gap is the reason for the zero-shot option, and the
next step is to measure it on the same held-out set.

Two bugs the evaluation caught and fixed (both have regression tests):
- Units like `mm` voted for *Dimensional* on every measured defect, so a 120 mm
  scratch was classified as a dimensional issue.
- Bare `short` voted for *Electrical*, so "qty 1 short" was read as a short circuit.

## Controlled-document citations and release gate

The tool also cites the requirement an NCR violates, from three **fictional**
controlled documents in `data/controlled_docs/` (QP-101 Rev B NCR Writing
Standard, QP-104 Rev C Visual Inspection of Transformer Components, QL-200
Rev A Defect Code List). The design follows the "lightweight constraint-aware
RAG" idea: simple retrieval, fixed rule checks before anything is shown, and
failed checks routed to a person.

- **Retrieval** (`ncr_assistant/retrieval.py`): TF-IDF over document clauses,
  standard library only. Only QP-104 acceptance criteria can be cited, and
  QL-200 defect-code synonyms route to the criterion they point to.
- **Release gate** (`ncr_assistant/gate.py`): an NCR is **Ready to submit**
  only if the description is observation-only and complete (QP-101 §4–5), the
  component is named, and a criterion is eligible for this component, condition
  and material (see "redesign" below). Test
  or meter results are held as outside QP-104's visual scope. Anything else
  gets **"Unknown — needs review"** (QP-101 §7.2) with the reasons listed.

### Results on frozen test sets

Each set was committed before it was scored, scored once, and never tuned
against. Descriptions were AI-drafted; the citation keys were reviewed and
approved by a quality inspector.

| Run | Configuration | Right citation released | Out-of-scope held | **Wrong citations released** |
|---|---|---|---|---|
| Validation set (20) | Search only | 5/14 top-1 | 0/6 | 15/20 |
| Test Set B (20) | Search + gate v1 | 10/14 | 2/6 | **7/20** |
| Test Set C (20) | Search + gate v2 | 9/14 (4 held) | 6/6 | **1/20** |

Search only on Set C released 6 wrong citations; gate v2 released 1.

What the runs taught:
- **Search alone never says "I don't know."** Any description containing
  "oil" matched an oil clause, even lab results and sample bottles.
- **Gate v1 assumed two checks were independent. They weren't.** Retrieval and
  the keyword classifier are both word-based, so they agreed on the same wrong
  word ("crack" → welds for a cracked bushing; "shipping" → handling damage).
- **Gate v2's scope rule came from the document itself:** QP-104 covers
  visual inspection, so test and meter results are held.
- The cost is held cases: correct citations sent to review. For an NCR, a
  hold costs an inspector a minute; a wrong citation can send the wrong
  disposition.

### Defects found in user testing, and the redesign

Manual testing of the live page by a quality inspector (Marcus Faulkner) found
four defects. Full records, root causes and screenshots:
[docs/KNOWN_DEFECTS.md](docs/KNOWN_DEFECTS.md).

| ID | Defect | Status |
|---|---|---|
| SW-NCR-002 | "approx 1 drop per 10 min" scored 75/100, measurement = No, though QP-101 §4.4 accepts a rate | Closed: rates recognized; regression test |
| SW-NCR-003 | "Scratches on porcelain" (HV bushing) cited §4.1 Coating and paint | Closed: component-aware citations (below); regression test |
| SW-NCR-004 | Bent, dented radiator fin released as §5.1 Shipping Preparation with no shipping context | Closed: Revision 2, validated on Set F |
| SW-NCR-005 | "Radiator fin" accepted as a location, giving 100/100 | Closed: Revision 2, validated on Set F |
| SW-NCR-006 | Score label "Actionable" shown when location is missing | Open, deferred (Minor) |
| SW-NCR-007 | "Main rating plate" not recognized as a location (false rejection) | Candidate, deferred to Revision 3 (Minor) |
| SW-NCR-008 | "Radiator 2 fins" accepted as located; parent identified, damaged fins not (false acceptance) | Candidate, deferred to Revision 3 (Major) |

SW-NCR-004 and -005 were found after the final validation round. Revision 2
(tag `rev2-freeze`) fixes them; it was frozen before Test Set F was written and
scored once against it. The Set E results above describe the code at
`set-e-freeze`.

### Revision 2 validation: Test Set F

| Test Set F (20, unseen) | Revision 2 (frozen) |
|---|---|
| **Wrong citations released** | **0/20** |
| Unsupported conditions held | 6/6 |
| Valid citations released | 12/14 |
| Valid citations withheld | 2/14 |
| SW-NCR-004 targeted checks | 4/5 |
| SW-NCR-005 location checks | 8/8 |
| Browser vs Python mismatches | 0 |

Both withheld citations were missing synonyms ("dispatch… transportation",
"metal shavings"): safe failures, routed to review. Caution: Set F was written
knowing what Revision 2 fixed, so it tests those fixes closely but is narrower
than Set E, where comparable code released 4 wrong citations in 20. One set of
20 is not proof; inspector review remains required.

**Release status.** Revision 2 is the current release and this development
cycle is closed. Open and candidate defects (SW-NCR-006, -007, -008, and the
Set F synonym gaps) are deferred to Revision 3, which will be frozen and
validated on a fresh test set. The inspector remains responsible for an
accurate, detailed NCR; the tool assists with that responsibility and does
not replace professional judgment.

The first fix for SW-NCR-003 was a narrow exception. On Test Set D (built to
probe component-vs-defect conflicts) it cut wrong releases only from 5/20 to
4/20: the problem was context, not one missing keyword, and adding an exception
per defect would not be maintainable.

**Component-aware citations.** Each QP-104 criterion now has a profile in
`data/controlled_docs/criteria_profiles.json`: what it governs (subject), the
conditions it lists, and materials it does not apply to, each restated from the
clause. A criterion can be cited only if its subject is in the component or
description, its condition is in the description, and no excluded material is
present. Retrieval only ranks eligible criteria; a specific clause beats a
general one; no fit or a tie goes to inspector review, showing the component's
own clause as related guidance, never as a confirmed violation. New behavior is
added by editing a profile, not code.

| Set D | Wrong citations released |
|---|---|
| Before any SW-NCR-003 fix (clean) | 5/20 |
| Narrow exception (exposed) | 4/20 |
| Component-aware profiles (exposed, development only) | 0/20 |

**These post-fix numbers are development results, not validation.** Set D and
all earlier sets were read while the profiles were written, and some profile
terms came directly from those cases.

### Final validation: Test Set E

The implementation was frozen (tag `set-e-freeze`) before Test Set E was
written or seen: 6 unsupported conditions, 6 component-vs-defect conflicts,
8 normal findings. It was scored once. Earlier versions were scored on the
same set for comparison.

| Test Set E (20, unseen) | Search only | Gate v2 (word agreement) | **Component-aware (frozen)** |
|---|---|---|---|
| **Wrong citations released** | 11/20 | 4/20 | **4/20** |
| Unsupported conditions held | 1/6 | 6/6 | 4/6 |
| Valid citations released | 8/14 | 5/14 | 8/14 |
| Valid citations withheld | 0/14 | 5/14 | 4/14 |

**The redesign did not reduce wrong releases on unseen data.** It released more
valid citations than gate v2 (8 vs 5), but cited two unsupported conditions
that gate v2 held: the riskier direction. Development results (1 wrong release
in 80 cases on Sets A–D) against 4 in 20 on Set E is a measured overfitting gap.

| Case | Error | Root cause |
|---|---|---|
| E-018 bent lifting lug → §4.10 | wrong release | Profile term "found" copied from earlier test cases (overfitting) |
| E-019 impact recorder absent → §5.1 | wrong release | "impact" has two meanings (handling damage vs impact recorder) |
| E-001 "clearance is acceptable" → §4.6 | wrong release | Negation not understood |
| E-005 winding moisture measured → §4.10 | wrong release | Measured-value wording not caught by the scope rule |
| E-007, E-009, E-014, E-016 | valid citation withheld | Synonyms missing: fractured, reversed, collects, absent |

**Conclusion.** Structured profiles made citation logic explainable and
maintainable (behavior lives in one data file traceable to each clause) but
not more accurate: word matching still fails on synonyms, negation and words
with two meanings. Releasing a wrong requirement 4 times in 20, plus the open
defects SW-NCR-004 and -005, means this tool must not cite or score without
inspector review in any real use. Set E was the final
planned round; no changes were made after scoring. Matching by meaning, not
words, is the next thing to evaluate.

Limits: test cases are few; the expected answers come from one reviewer,
not an independent panel; keyword matching misses wording the documents don't
use ("fins pushed inward"). Matching by meaning is the next step to measure.

## Run it

```bash
pip install -r requirements.txt
python app.py                                         # UI at http://localhost:7860
python -m pytest -q                                   # 48 tests, incl. Python/JS parity (needs Node)
python evaluate_citations.py data/qp104_test_set_c.csv  # citation + gate results
python evaluate.py                                    # tuning set
python evaluate.py --data data/holdout_ncr_descriptions.csv   # honest number
pip install transformers torch && python evaluate.py --model --data data/holdout_ncr_descriptions.csv
```

## Deploy free (Hugging Face Static Space)

Server-backed Gradio Spaces need a paid plan, so the public version is a
single self-contained web page with **no external dependencies**:

```bash
python build_static.py    # writes space/index.html and space/README.md
```

Create a Space with the **Static** SDK and upload the two files from `space/`.

How it stays a single source of truth: `build_static.py` exports the
vocabulary and regex patterns from `ncr_assistant/` into the page as JSON, and
`web/engine.js` mirrors only the scoring logic. `tests/test_web_parity.py`
runs every dataset row and edge case through both engines and fails on any
difference in score, grade, flags, feedback, or category ranking.

*Why not Gradio-Lite?* It installs Python packages in the browser at load
time, and an upstream `huggingface-hub` release broke that install. A page
with no dependencies can't be broken that way, and it loads instantly.

The web build uses the keyword classifier only; the zero-shot model needs a
server. Regenerate `space/` after any change to `ncr_assistant/`.

## Adapting it

The category scheme and vocabulary are generic and illustrative. To fit a
specific product line, edit `CATEGORIES` in `classifier.py` and the term lists
in `rules.py`, add examples to the tuning CSV, and **keep a held-out set you
never tune against**.

## Data

All descriptions in `data/` are **synthetic**, written for this project to
resemble general manufacturing and power-transformer defects. The controlled
documents are **fictional** and carry a banner saying so. No company records,
procedures, or proprietary defect codes are included. Don't paste
proprietary or customer information into a public deployment.

## Roadmap

- [ ] Measure the zero-shot classifier on the held-out set
- [ ] Grow the held-out set to 50+ rows for a stable estimate
- [ ] Fine-tune a small model (e.g., DistilBERT) once there's enough labeled data
- [ ] "Suggest a rewrite" for descriptions graded Rewrite

## License

MIT, see `LICENSE`.

---
Built by Marcus Faulkner, Quality Inspector.
