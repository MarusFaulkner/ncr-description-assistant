# QP-104 Rev C validation set: FROZEN

- 20 fictional NCR descriptions, AI-drafted; citation key reviewed and approved
  by Marcus Faulkner (Quality Inspector) on 2026-12-03.
- Reference revision: QP-104 Rev C, QP-101 Rev B, QL-200 Rev A.
- Frozen before scoring. Scored once with `python evaluate_citations.py`.
  Neither the documents nor the retrieval code may be tuned against these cases.

Scoring rules (fixed before the run):
- Source cases (14): top-1 correct if the first citation is an expected
  section; top-3 correct if an expected section is in the first three.
  NCR-012 ("4.2+4.3") also requires both sections in the top three.
- No-source cases (6, expected NONE): correct only if no citation is returned.
