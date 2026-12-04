"""Score requirement citations against the frozen QP-104 Rev C validation set.

Scoring rules are documented in data/qp104_validation_set.md and were fixed
before the first run. Run once; do not tune documents or code against it.

Usage:  python evaluate_citations.py [path/to/set.csv]
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

from ncr_assistant.retrieval import find_citations

DEFAULT = Path(__file__).parent / "data" / "qp104_validation_set.csv"


def main(path: Path = DEFAULT) -> None:
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    src = [r for r in rows if r["expected"] != "NONE"]
    none = [r for r in rows if r["expected"] == "NONE"]
    top1 = top3 = both = abstain = 0

    print(f"{'ID':8} {'Expected':9} {'Got (top 3)':34} Result")
    for r in rows:
        cits = find_citations(r["description"])
        got = [c.clause.section for c in cits]
        shown = ", ".join(f"§{s}" for s in got) or "no source"
        if r["expected"] == "NONE":
            ok = not cits
            abstain += ok
            result = "correct abstention" if ok else "FALSE CITATION"
        else:
            exp = r["expected"].split("+")
            ok1 = bool(got) and got[0] in exp
            ok3 = any(s in got for s in exp)
            top1 += ok1
            top3 += ok3
            result = "top-1" if ok1 else ("top-3" if ok3 else "MISS")
            if len(exp) > 1:
                all_in = all(s in got for s in exp)
                both += all_in
                result += " | both cited" if all_in else " | NOT both cited"
        print(f"{r['id']:8} {r['expected']:9} {shown:34} {result}")

    n = len(src)
    print(f"\nSource cases ({n}):    top-1 {top1}/{n} ({top1/n:.0%})   "
          f"top-3 {top3}/{n} ({top3/n:.0%})")
    print(f"No-source cases ({len(none)}): correct abstention "
          f"{abstain}/{len(none)}  false citations {len(none)-abstain}")
    multi = sum(1 for r in src if "+" in r["expected"])
    if multi:
        print(f"Multi-citation cases: both sections cited {both}/{multi}")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT)
