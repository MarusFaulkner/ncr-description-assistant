"""One-off scorer for Test Set F (Revision 2). Run once: python results/score_set_f.py"""
import csv, json, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from build_static import engine_config
from ncr_assistant import gate

rows = list(csv.DictReader((ROOT / "data/qp104_test_set_f.csv").open(encoding="utf-8")))
js = json.loads(subprocess.run(
    ["node", "-e", "const {makeEngine}=require(process.argv[1]);"
     "const i=JSON.parse(require('fs').readFileSync(0,'utf8'));const e=makeEngine(i.cfg);"
     "console.log(JSON.stringify(i.rows.map(r=>{const g=e.evaluate(r.description,r.component,'');"
     "return {ref:g.requirement_ref,status:g.status,loc:g.report.has_location,reasons:g.reasons};})))",
     str(ROOT / "web/engine.js")],
    input=json.dumps({"cfg": engine_config(), "rows": rows}),
    capture_output=True, text=True, check=True).stdout)

sel = holds = wrong = withheld = 0
t004 = t005 = 0
mismatch = []
print(f"{'ID':6} {'Exp':5} {'Released':20} {'Loc':4} Result")
for r, j in zip(rows, js):
    g = gate.evaluate(r["description"], r["component"])
    if (j["ref"], j["status"], j["loc"], j["reasons"]) != (g.requirement_ref, g.status, g.report.has_location, g.reasons):
        mismatch.append(r["id"])
    sec = g.citation.clause.section if g.citation else None
    if r["expected"] == "NONE":
        ok = sec is None; holds += ok; wrong += not ok
        res = "correct hold" if ok else "WRONG CITATION RELEASED"
    elif sec is None:
        withheld += 1; ok = False; res = "valid citation WITHHELD"
    elif sec == r["expected"]:
        sel += 1; ok = True; res = "correct citation"
    else:
        wrong += 1; ok = False; res = "WRONG CITATION RELEASED"
    if r["id"] in ("F-001", "F-002", "F-013", "F-014", "F-015"):
        t004 += ok; res += "  [004 " + ("pass" if ok else "FAIL") + "]"
    if r["location"]:
        lok = g.report.has_location == (r["location"] == "sufficient")
        t005 += lok; res += "  [005 loc " + ("pass" if lok else "FAIL") + "]"
    print(f"{r['id']:6} {r['expected']:5} {g.requirement_ref:20.20} {'Yes' if g.report.has_location else 'No':4} {res}")

print(f"\nCorrect supported citation selections: {sel}/14")
print(f"Correct unsupported holds:            {holds}/6")
print(f"Wrong citations released:             {wrong}/20")
print(f"Valid citations incorrectly withheld: {withheld}/14")
print(f"SW-NCR-004 targeted checks:           {t004}/5")
print(f"SW-NCR-005 location checks (marked):  {t005}/{sum(1 for r in rows if r['location'])}")
print(f"Overall citation decision accuracy:   {sel + holds}/20")
print(f"Browser vs Python mismatches:         {len(mismatch)} {mismatch}")
