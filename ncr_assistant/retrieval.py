"""Find the controlled-document clause an NCR description should cite.

Design follows the "lightweight constraint-aware RAG" idea: plain TF-IDF
retrieval over a small, versioned document set, so every suggestion can be
traced to a document number, revision, and section. Nothing is generated.
If no clause matches well enough, the tool says so instead of guessing.

The document set in data/controlled_docs/ is FICTIONAL, written for this
portfolio project. It is not any real company's procedure.

Standard library only, so the same logic can be mirrored in web/engine.js.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path

DOCS_DIR = Path(__file__).resolve().parent.parent / "data" / "controlled_docs"

# Below this cosine similarity a match is too weak to cite.
MIN_SCORE = 0.10  # chosen on the tuning set only (top-3 30->34 of 38)

STOPWORDS = frozenset(
    """a an and are as at be by for from has have in into is it its of on or
    shall the to was were with not no any all each per when where which this
    that than then must will""".split()
)

# Procedure boilerplate: words that appear across many clauses ("as required
# by the order", "record on the inspection record") and say nothing about
# WHICH criterion applies. Without this, "lunch order" cited QP-104 §5.2.
DOMAIN_STOPWORDS = frozenset(
    """order required require record records inspect inspected inspection
    unit specified applicable acceptable rejectable reject criteria""".split()
)


@dataclass(frozen=True)
class Clause:
    doc_id: str
    revision: str
    doc_title: str
    section: str  # e.g. "4.2"
    title: str    # e.g. "Oil leaks"
    text: str

    @property
    def citation(self) -> str:
        return f"{self.doc_id} Rev {self.revision} §{self.section}"


@dataclass(frozen=True)
class Hit:
    clause: Clause
    score: float


def stem(word: str) -> str:
    """Tiny suffix stripper: gaskets/gasketed -> gasket, leaking -> leak."""
    for suffix in ("ing", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            if suffix == "s" and word.endswith("ss"):
                return word
            return word[: -len(suffix)]
    return word


def tokenize(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return [stem(w) for w in words
            if w not in STOPWORDS and w not in DOMAIN_STOPWORDS and len(w) > 1]


def _parse_front_matter(raw: str) -> tuple[dict[str, str], str]:
    m = re.match(r"---\n(.*?)\n---\n", raw, re.S)
    if not m:
        raise ValueError("controlled document is missing its front matter")
    meta = dict(line.split(": ", 1) for line in m.group(1).splitlines())
    return meta, raw[m.end():]


def _clause_title(text: str, heading: str) -> str:
    """'Oil leaks. No active leak...' -> 'Oil leaks'; long sentences -> heading."""
    first = text.split(". ", 1)[0].rstrip(".")
    return first if len(first.split()) <= 6 else heading


def parse_document(raw: str) -> list[Clause]:
    meta, body = _parse_front_matter(raw)
    clauses: list[Clause] = []
    heading_num, heading = "", ""
    for block in re.split(r"\n\s*\n", body):
        block = " ".join(line.strip() for line in block.strip().splitlines())
        if not block or block.startswith(">"):
            continue  # skip blank lines and the "fictional document" banner
        h = re.match(r"##\s+(\d+)\s+(.*)", block)
        if h:
            heading_num, heading = h.group(1), h.group(2)
            continue
        c = re.match(r"(\d+\.\d+)\s+(.*)", block)
        if c:
            section, text = c.group(1), c.group(2)
        else:
            section, text = heading_num, block
        clauses.append(
            Clause(
                doc_id=meta["doc_id"],
                revision=meta["revision"],
                doc_title=meta["title"],
                section=section,
                title=_clause_title(text, heading),
                text=text,
            )
        )
    return clauses


def load_clauses(docs_dir: Path = DOCS_DIR) -> list[Clause]:
    clauses: list[Clause] = []
    for path in sorted(docs_dir.glob("*.md")):
        clauses.extend(parse_document(path.read_text(encoding="utf-8")))
    return clauses


class Index:
    """TF-IDF index over clauses. The title is counted twice to weight it."""

    def __init__(self, clauses: list[Clause]):
        self.clauses = clauses
        docs = [tokenize(f"{c.title} {c.title} {c.text}") for c in clauses]
        n = len(docs)
        df: dict[str, int] = {}
        for toks in docs:
            for t in set(toks):
                df[t] = df.get(t, 0) + 1
        self.idf = {t: math.log((n + 1) / (d + 1)) + 1 for t, d in df.items()}
        self.vectors = [self._vector(toks) for toks in docs]

    def _vector(self, tokens: list[str]) -> dict[str, float]:
        tf: dict[str, int] = {}
        for t in tokens:
            if t in self.idf:  # words not in any document carry no signal
                tf[t] = tf.get(t, 0) + 1
        vec = {t: c * self.idf[t] for t, c in tf.items()}
        norm = math.sqrt(sum(v * v for v in vec.values()))
        return {t: v / norm for t, v in vec.items()} if norm else {}

    def search(self, query: str, k: int = 3, min_score: float = MIN_SCORE) -> list[Hit]:
        q = self._vector(tokenize(query))
        if not q:
            return []
        hits = [
            Hit(c, sum(w * v.get(t, 0.0) for t, w in q.items()))
            for c, v in zip(self.clauses, self.vectors)
        ]
        hits = [h for h in hits if h.score >= min_score]
        hits.sort(key=lambda h: (-h.score, h.clause.doc_id, h.clause.section))
        return hits[:k]


# --- Requirement citation ----------------------------------------------------
#
# Only acceptance criteria may be cited as an NCR's requirement reference
# (QP-101 §4.5). Procedural text (purpose, scope, examples) is never cited.
CRITERIA_DOC = "QP-104"
CRITERIA_SECTIONS = ("4.", "5.")  # acceptance criteria and shipping preparation
CODE_DOC = "QL-200"
CODE_SECTION = "3."  # the defect code entries


@dataclass(frozen=True)
class Citation:
    clause: Clause            # the QP-104 criterion being cited
    score: float
    via_code: str | None      # e.g. "SC" when matched through a QL-200 code


def _is_criterion(c: Clause) -> bool:
    return c.doc_id == CRITERIA_DOC and c.section.startswith(CRITERIA_SECTIONS)


def _is_code(c: Clause) -> bool:
    return c.doc_id == CODE_DOC and c.section.startswith(CODE_SECTION)


def code_of(c: Clause) -> str:
    """'LK — Leak' -> 'LK'."""
    return c.title.split()[0]


def code_targets(c: Clause) -> list[str]:
    """Sections of QP-104 a QL-200 code entry points to ('§4.7 and §4.8')."""
    tail = c.text.split("Criteria:", 1)[-1]
    return re.findall(r"§(\d+\.\d+)", tail)


class CitationFinder:
    """Ranks QP-104 criteria for a description.

    A criterion scores the higher of (a) its own TF-IDF match and (b) the match
    of any QL-200 defect code that points to it, so defect-code synonyms such
    as "seep" or "flatness" lead to the right criterion.
    """

    def __init__(self, clauses: list[Clause]):
        self.criteria = {c.section: c for c in clauses if _is_criterion(c)}
        self.index = Index([c for c in clauses if _is_criterion(c) or _is_code(c)])

    def find(self, description: str, k: int = 3,
             min_score: float = MIN_SCORE) -> list[Citation]:
        best: dict[str, Citation] = {}
        for hit in self.index.search(description, k=len(self.index.clauses),
                                     min_score=min_score):
            c = hit.clause
            if _is_criterion(c):
                targets, via = [c.section], None
            else:
                targets, via = code_targets(c), code_of(c)
            for sec in targets:
                if sec not in self.criteria:
                    continue
                cur = best.get(sec)
                if cur is None or hit.score > cur.score:
                    best[sec] = Citation(self.criteria[sec], hit.score, via)
        ranked = sorted(best.values(),
                        key=lambda x: (-x.score, x.clause.section))
        return ranked[:k]


_default_finder: CitationFinder | None = None


def find_citations(description: str, k: int = 3,
                   min_score: float = MIN_SCORE) -> list[Citation]:
    """Suggest QP-104 criteria to cite; empty list means 'no controlled source'."""
    global _default_finder
    if _default_finder is None:
        _default_finder = CitationFinder(load_clauses())
    return _default_finder.find(description, k=k, min_score=min_score)
