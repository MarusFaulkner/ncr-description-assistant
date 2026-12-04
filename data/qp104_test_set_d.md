# QP-104 Rev C Test Set D: FROZEN (component-aware citations)

- 20 fictional cases with a Component field (14 supported, 6 no-source),
  AI-drafted; key submitted by Marcus Faulkner (Quality Inspector) on 2026-12-04.
- Purpose: measure the SW-NCR-003 fix (component context in citations).
- **Exposure disclosure:** this set reached the developer BEFORE the fix was
  written, contrary to its own control "freeze implementation before exposure".
  - The BEFORE run (code at 61da5f6, frozen before the set arrived) is clean.
  - The AFTER run is EXPOSED: the developer had read these cases while writing
    the fix. Treat it as a regression check, not a held-out estimate. A clean
    estimate needs a new set written after the fix is frozen.
- SW-NCR-003 itself (HV bushing #2, "scratches on porcelain") is a regression
  test, not part of this set.
- Scoring: citation decision only (component from the CSV). Report correct
  citations, correct abstentions, wrong releases (context errors), and
  incorrect withholding (held source cases).
