"""Prove the browser engine (web/engine.js) matches the Python engine.

Runs every row of both datasets, plus edge cases, through Node and compares
score, grade, flags, feedback, and category ranking with the Python result.
Skipped automatically if Node isn't installed.
"""

import csv
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from build_static import engine_config
from ncr_assistant import check_description, keyword_classify

ROOT = Path(__file__).resolve().parent.parent
EDGE_CASES = [
    "", "   ", "bad", "probably maybe because due to",
    "x3 bolts loose at pos. #4, " + "word " * 40,
    "Oil weep, 2.5 mm, qty 3, item 12, h1 terminal",
    "Scratch on cover, 120 mm long",
    "Valve not installed, qty 1 short",
]

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")


def _texts() -> list[str]:
    texts = list(EDGE_CASES)
    for name in ("synthetic_ncr_descriptions.csv", "holdout_ncr_descriptions.csv"):
        with (ROOT / "data" / name).open(encoding="utf-8") as f:
            texts += [r["description"] for r in csv.DictReader(f)]
    return texts


def _run_js(texts: list[str]) -> list[dict]:
    script = (
        "const {makeEngine}=require(process.argv[1]);"
        "const inp=JSON.parse(require('fs').readFileSync(0,'utf8'));"
        "const e=makeEngine(inp.cfg);"
        "console.log(JSON.stringify(inp.texts.map(t=>({r:e.checkDescription(t),c:e.keywordClassify(t)}))));"
    )
    proc = subprocess.run(
        ["node", "-e", script, str(ROOT / "web" / "engine.js")],
        input=json.dumps({"cfg": engine_config(), "texts": texts}),
        capture_output=True, text=True, check=True,
    )
    return json.loads(proc.stdout)


def test_js_matches_python_on_every_row():
    texts = _texts()
    js_results = _run_js(texts)
    assert len(js_results) == len(texts)
    for text, js in zip(texts, js_results):
        py = check_description(text)
        r = js["r"]
        assert r["score"] == py.score, text
        assert r["grade"] == py.grade, text
        assert r["has_condition"] == py.has_condition, text
        assert r["has_location"] == py.has_location, text
        assert r["has_measurement"] == py.has_measurement, text
        assert r["cause_speculation"] == py.cause_speculation, text
        assert r["feedback"] == py.feedback, text

        py_cats = list(keyword_classify(text).items())
        js_cats = [tuple(x) for x in js["c"]]
        assert [c for c, _ in js_cats] == [c for c, _ in py_cats], text
        for (_, a), (_, b) in zip(js_cats, py_cats):
            assert a == pytest.approx(b), text


# --- Citations and release gate ----------------------------------------------

from ncr_assistant import gate  # noqa: E402
from ncr_assistant.retrieval import find_citations  # noqa: E402

GATE_CASES = [
    # (description, component, requirement_ref)
    ("Oil weep at HV bushing #2 flange gasket, approx 1 drop per 10 min", "HV bushing #2", ""),
    ("Oil weep at HV bushing #2 flange gasket, approx 1 drop per 10 min", "", ""),
    ("Oil weep at HV bushing #2 flange gasket, approx 1 drop per 10 min", "bushing", "QP-104 §4.1"),
    ("Oil weep at HV bushing #2 flange gasket, approx 1 drop per 10 min", "bushing", "QP-104 Rev C §4.2"),
    ("Oil weep at HV bushing #2 flange gasket, approx 1 drop per 10 min", "bushing", "QP-104 §9.9"),
    ("Oil weep at HV bushing #2 flange gasket, approx 1 drop per 10 min", "bushing", "see spec"),
    ("Meter reads 2 ohms across the bonding connection", "bond", ""),
    ("lunch order for second shift", "x", ""),
    ("scratches on porcelain", "HV bushing #2", ""),
    ("Radiator fin is bent 3 inches and has a 4mm dent.", "Radiator", ""),
    ("Radiator #2 outer fin dented 4 mm, found on receipt at site", "Radiator #2", ""),
    ("Radiator #2, outer fin, third row from top, bent approximately 3 inches with a 4 mm dent.", "Radiator", ""),
    ("Bolt loose", "Cover", ""),
    ("Tank front panel paint blistered, 4 places, each approx 10 mm", "Tank front panel", ""),
]


def _all_texts() -> list[str]:
    texts = _texts()
    for name in ("qp104_validation_set.csv", "qp104_test_set_b.csv", "qp104_test_set_c.csv",
                 "qp104_test_set_d.csv", "qp104_test_set_e.csv"):
        with (ROOT / "data" / name).open(encoding="utf-8") as f:
            texts += [r["description"] for r in csv.DictReader(f)]
    return texts


def _run_js_gate(cases: list[tuple[str, str, str]]) -> list[dict]:
    script = (
        "const {makeEngine}=require(process.argv[1]);"
        "const inp=JSON.parse(require('fs').readFileSync(0,'utf8'));"
        "const e=makeEngine(inp.cfg);"
        "console.log(JSON.stringify(inp.cases.map(([d,c,r])=>{"
        "const g=e.evaluate(d,c,r);"
        "return {f:e.findCitations(d).map(x=>[x.clause.section,x.via_code,x.score]),"
        "status:g.status,ref:g.requirement_ref,code:g.defect_code,cat:g.category,reasons:g.reasons,rel:g.related_guidance};})));"
    )
    proc = subprocess.run(
        ["node", "-e", script, str(ROOT / "web" / "engine.js")],
        input=json.dumps({"cfg": engine_config(), "cases": cases}),
        capture_output=True, text=True, check=True,
    )
    return json.loads(proc.stdout)


def _set_d_cases() -> list[tuple[str, str, str]]:
    out = []
    for name in ("qp104_test_set_d.csv", "qp104_test_set_e.csv"):
        with (ROOT / "data" / name).open(encoding="utf-8") as f:
            out += [(r["description"], r["component"], "") for r in csv.DictReader(f)]
    return out


def test_js_citations_and_gate_match_python():
    cases = [(t, "component", "") for t in _all_texts()] + GATE_CASES + _set_d_cases()
    js_results = _run_js_gate(cases)
    assert len(js_results) == len(cases)
    for (desc, comp, ref), js in zip(cases, js_results):
        py_cits = find_citations(desc)
        assert [s for s, _, _ in js["f"]] == [c.clause.section for c in py_cits], desc
        assert [v for _, v, _ in js["f"]] == [c.via_code for c in py_cits], desc
        for (_, _, a), c in zip(js["f"], py_cits):
            assert a == pytest.approx(c.score), desc
        g = gate.evaluate(desc, comp, ref)
        assert js["status"] == g.status, desc
        assert js["ref"] == g.requirement_ref, desc
        assert js["code"] == g.defect_code, desc
        assert js["cat"] == g.category, desc
        assert js["reasons"] == g.reasons, (desc, comp, ref)
        assert js["rel"] == g.related_guidance, desc
