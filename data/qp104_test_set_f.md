# QP-104 Rev C Test Set F: FROZEN (Revision 2 validation)

- 20 fictional cases (6 unsupported, 6 component-vs-defect conflicts, 8 normal),
  AI-drafted; key and location expectations submitted by Marcus Faulkner
  (Quality Inspector) on 2026-12-04.
- Revision 2 frozen BEFORE this set was seen: tag `rev2-freeze` (commit
  584aded), fingerprint b6fb28d5db09845d, confirmed before the set was opened.
- Scored once. Citation eligibility scored separately from readiness.
  Targeted checks: SW-NCR-004 = F-001/002 held and F-013/014/015 correctly
  released (/5); SW-NCR-005 = location No for F-007/008 and Yes for
  F-016/017 (/4). Browser and Python compared on every case.
- The 'location' column (sufficient/insufficient) is the inspector's expected
  location result for the SW-NCR-005 checks; blank means not assessed.
