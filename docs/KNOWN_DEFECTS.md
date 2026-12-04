# Known defects register

Defects found after release, with root cause and status. Kept so that the
tool's limits are recorded, not hidden.

**Revision 2** (tag `rev2-freeze`) fixes SW-NCR-004 and SW-NCR-005. It was
frozen before Test Set F was written and scored once against it: 0/20 wrong
citations released, 18/20 correct decisions, 2 valid citations withheld.

**Change control.** Test Set E was the final planned validation round,
scored against the implementation frozen at tag `set-e-freeze` (commit
d4c5035). Defects still open below are **deferred**: the matching logic is
not changed in this release, so the Set E results continue to describe the
code that is published. Fixes go into the next revision, followed by a fresh,
independently written test set.

| ID | Title | Found by | Severity | Status |
|---|---|---|---|---|
| SW-NCR-002 | Leak rate not counted as a measurement | Marcus Faulkner, manual inspector testing | Minor | **Closed**: fixed in 61da5f6, regression test |
| SW-NCR-003 | Coating requirement cited for porcelain damage | Marcus Faulkner, manual inspector testing | Major | **Closed**: component-aware citations (d4c5035), regression test |
| SW-NCR-004 | Shipping-damage requirement released without shipping context | Marcus Faulkner, manual inspector testing | Major | **Closed**: fixed in Revision 2, validated on Test Set F (4/5 targeted checks; the miss was held, not wrong) |
| SW-NCR-005 | Component feature accepted as a defect location | Marcus Faulkner, manual inspector testing | Major | **Closed**: fixed in Revision 2, validated on Test Set F (8/8 location checks) |
| SW-NCR-006 | "Actionable" label shown when the location is missing | Found while verifying the SW-NCR-005 fix | Minor | **Open, deferred** |

Severity: **Major** = wrong requirement released or wrong readiness decision
(can mislead a disposition). **Minor** = wrong score with the correct gate
decision.

---

## SW-NCR-002: Leak rate not counted as a measurement (closed)

| Field | Finding |
|---|---|
| Input | Component: HV bushing #2. Description: "Oil weep at HV bushing #2 flange gasket, approx 1 drop per 10 min" |
| Actual | Actionable 75/100; "Measured value with units: No" |
| Expected | Measurement = Yes; QP-101 Rev B §4.4 accepts a rate as quantity/extent |
| Root cause | Rate rule existed in the release gate but not in the description scorer (same rule defined twice) |
| Corrective action | Rate recognized in `rules.py`; duplicate removed from `gate.py`; regression test `test_leak_rate_counts_as_measurement` |
| Evidence | ![SW-NCR-002](defects/SW-NCR-002_rate-not-measurement.png) |

Related finding fixed at the same time: the defect-code "100%" was relabeled
as keyword match share, not confidence.

## SW-NCR-003: Coating requirement cited for porcelain damage (closed)

| Field | Finding |
|---|---|
| Input | Component: HV bushing #2. Description: "scratches on porcelain" |
| Actual | Suggested QP-104 Rev C §4.1 Coating and paint |
| Expected | Withhold citation; inspector review. §4.7 may be shown as related guidance, not as a confirmed violation (Rev C has no criterion for porcelain scratches) |
| Root cause | Keyword "scratch" mapped to coating; component and material were ignored |
| Corrective action | Narrow exception (insufficient on Test Set D), then component-aware criterion profiles (d4c5035); regression test `test_sw_ncr_003_coating_citation_withheld_on_porcelain` |
| Evidence | ![SW-NCR-003](defects/SW-NCR-003_porcelain-coating-citation.png) |

## SW-NCR-004: Shipping-damage requirement released without shipping context (open, deferred)

| Field | Finding |
|---|---|
| Input | Component: Radiator. Description: "Radiator fin is bent 3 inches and has a 4mm dent." |
| Actual | QP-104 Rev C §5.1 released; **Ready to submit** |
| Expected | Unknown — needs review |
| Why | §5.1 is in Shipping Preparation and applies to handling damage found before crating and on receipt; the NCR states no shipping stage. §4.6 Dimensions cannot be confirmed either: no dimensional requirement or tolerance is stated |
| Suspected root cause | The §5.1 profile matches any component with "bent" or "dent" and does not check inspection-stage context (crating, shipment, transit, receipt) |
| Corrective action (Revision 2) | §5.1 and §5.3 profiles require stage context (crating, shipment, transit, receipt, pallet/packaging); otherwise held, with §5.1 as related guidance. Regression tests `test_sw_ncr_004_shipping_clause_needs_stage_context`, `test_shipping_clause_released_when_stage_is_stated` |
| Evidence | ![SW-NCR-004 and SW-NCR-005](defects/SW-NCR-004-005_radiator-fin.png) |

## SW-NCR-005: Component feature accepted as a defect location (open, deferred)

| Field | Finding |
|---|---|
| Input | Same as SW-NCR-004 |
| Actual | Location: Yes; Actionable 100/100 |
| Expected | Location: No. "Radiator fin" names a feature, not which fin or where; an inspector could not find it on a unit with many fins |
| Impact | Incorrect 100/100 actionability score; a description that would be returned under QP-101 §4.2 is shown as complete |
| Suspected root cause | Location check accepts a part or feature word as a location; it does not require an identifier (number, row, side, position) |
| Example of sufficient detail (fictional) | "Radiator #2, outer fin, third row from top, bent approximately 3 inches with a 4 mm dent." This shows location detail only; it does not confirm which acceptance criterion applies |
| Corrective action (Revision 2) | A part a unit has many of (fin, bolt, stud, nut, screw, washer, tube, skirt, radiator, bushing, terminal) counts as a location only with a position qualifier or identifier (side, row, HV/LV, "#2", "4 of 12"). Regression tests `test_sw_ncr_005_repeated_feature_is_not_a_location`, `test_repeated_feature_with_position_is_a_location` |
| Evidence | Same screenshot as SW-NCR-004 |

## SW-NCR-006: "Actionable" label shown when the location is missing (open, deferred)

| Field | Finding |
|---|---|
| Input | Component: Radiator. Description: "Radiator fin is bent 3 inches and has a 4mm dent." (after Revision 2) |
| Actual | Location: No, release gate holds the NCR, but the score reads "Actionable: 75/100" |
| Expected | A description missing a required QP-101 §4 element should not be labeled Actionable |
| Root cause | The original 0–100 score labels 75 and above "Actionable"; condition + measurement + length reach 75 without a location |
| Why deferred | Changing the grade bands changes the original description scorer and its published held-out results; it belongs in a separate revision with its own evaluation. The release gate decision is correct. |

## Observations from Test Set F

- F-015 "dispatch preparation… for transportation": stage words not in the §5
  stage list, so a valid §5.3 citation was withheld (safe failure).
- F-012 "metal shavings": synonym missing from the §4.10 profile; valid
  citation withheld (safe failure).

## Candidate defects (deferred to Revision 3)

Found by Marcus Faulkner, manual inspector testing, after Revision 2 was
validated. Documentation only: the Revision 2 application logic is unchanged,
and its frozen baseline (`rev2-freeze`) and Test Set F results stand.

| ID | Finding | Failure type | Severity | Status |
|---|---|---|---|---|
| SW-NCR-007 | "Main rating plate" not recognized as a sufficient location | False rejection | Minor | Candidate, deferred to Revision 3 |
| SW-NCR-008 | Parent assembly identified, but the affected sub-features not located | False acceptance | Major | Candidate, deferred to Revision 3 |

### SW-NCR-007: Rating plate not recognized as a location (candidate)

| Field | Finding |
|---|---|
| Input | Test Set F, F-020. Component: Transformer nameplate. Description: "Main rating plate serial number 26048 differs from order serial number 26084." |
| Actual | Location: No |
| Expected | Location: Yes; a single, uniquely identified plate is a sufficient location |
| Suspected root cause | "rating plate" is not a location term ("nameplate" is) |
| Impact | Safe direction: a complete description is marked incomplete |

### SW-NCR-008: Sub-feature of an identified assembly accepted as located (candidate)

| Field | Finding |
|---|---|
| Input | Component: Radiator. Description: "Radiator 2 fins is bent 3 inches, and have a 4mm dent." (live Revision 2) |
| Actual | Location: Yes; Actionable 100/100. Citation correctly held (no shipping stage) |
| Expected | Location: No. "Radiator 2" identifies the parent assembly, not which fins are damaged; an inspector would still have to search every fin on radiator 2 |
| Suspected root cause | Insufficient sub-component location validation: an identifier on the parent assembly ("radiator 2") satisfies the repeated-feature rule, which does not check whether the defect is on a repeated sub-feature (fin, shed, tube) needing its own position |
| Impact | False acceptance: an NCR that would be returned under QP-101 §4.2 is shown as complete |
| Planned correction (Revision 3) | When a repeated sub-feature is named, require its own position (e.g., "fins 3–5, outer row, top"), not only the parent's identifier; validate on a fresh test set |

Responsibility: the inspector remains responsible for an accurate, detailed
NCR. The tool assists with that responsibility; it does not replace
professional judgment.
