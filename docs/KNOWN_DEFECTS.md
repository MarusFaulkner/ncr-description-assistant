# Known defects register

Defects found after release, with root cause and status. Kept so that the
tool's limits are recorded, not hidden.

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
| SW-NCR-004 | Shipping-damage requirement released without shipping context | Marcus Faulkner, manual inspector testing | Major | **Open, deferred** |
| SW-NCR-005 | Component feature accepted as a defect location | Marcus Faulkner, manual inspector testing | Major | **Open, deferred** |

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
| Planned correction | Require stage context for §5 clauses; otherwise hold, with related guidance |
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
| Planned correction | Require a position identifier when the location is a repeated feature (fin, bolt, tube, skirt) |
| Evidence | Same screenshot as SW-NCR-004 |
