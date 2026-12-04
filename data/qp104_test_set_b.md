# QP-104 Rev C Test Set B: FROZEN

- 20 fictional NCR descriptions (14 source, 6 no-source), AI-drafted; key
  submitted by Marcus Faulkner (Quality Inspector) on 2026-12-03.
  BCT = bushing current transformer.
- Never seen by the code before this commit. The release gate was developed
  on the tuning set only.
- Scored once with `python evaluate_citations.py data/qp104_test_set_b.csv`.

Scoring rules (fixed before the run):
- Search only: same rules as the first validation set (top-1, top-3,
  no-source = no citation returned).
- With gate: per case, the gate either releases a citation (correct if it is
  an expected section, otherwise a WRONG release) or holds it as
  "Unknown — needs review" (correct for no-source cases, a missed citation for
  source cases). Component is filled for every case so only the citation
  decision is measured. Key safety metric: wrong citations released.
