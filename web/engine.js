/*
 * Browser port of ncr_assistant (rules.py, keyword classifier, retrieval.py, gate.py).
 *
 * The vocabulary and regex patterns are NOT duplicated here: build_static.py
 * exports them from the Python modules into CFG, so the Python code stays the
 * single source of truth. Only the scoring logic is mirrored, and
 * tests/test_web_parity.py proves it matches Python on every dataset row.
 */
function makeEngine(CFG) {
  const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  // Prefix match on a word boundary, same as Python r"\b" + re.escape(term).
  const findTerms = (text, terms) =>
    terms.filter((t) => new RegExp("\\b" + esc(t)).test(text));

  function grade(score) {
    if (score >= 75) return "Actionable";
    if (score >= 50) return "Needs detail";
    return "Rewrite";
  }

  function checkDescription(text) {
    const clean = (text || "").trim();
    const lower = clean.toLowerCase();
    const words = clean.match(/\S+/g) || [];

    const conditions = findTerms(lower, CFG.condition_terms);
    // SW-NCR-005: a repeated feature (fin, bolt, radiator...) needs a position.
    const extraFeatures = CFG.repeated_features.filter((f) => !CFG.location_terms.includes(f));
    const featureHits = findTerms(lower, CFG.location_terms.concat(extraFeatures));
    const patternHit = CFG.location_patterns.some((p) => new RegExp(p).test(lower));
    const locates = featureHits.length > 0 && (
      featureHits.some((f) => !CFG.repeated_features.includes(f)) ||
      findTerms(lower, CFG.position_qualifiers).length > 0 ||
      CFG.identifier_patterns.concat(CFG.location_patterns).some((p) => new RegExp(p).test(lower)));
    const hasLocation = patternHit || locates;
    const onlyRepeated = featureHits.length > 0 && !hasLocation;
    const hasMeasurement = new RegExp(CFG.measurement_pattern, "i").test(lower);
    const vague = findTerms(lower, CFG.vague_terms);
    const cause = [];
    for (const p of CFG.cause_patterns) {
      for (const m of lower.matchAll(new RegExp(p, "g"))) cause.push(m[0]);
    }

    let score = 0;
    const feedback = [];

    if (conditions.length) score += 30;
    else feedback.push("Name the observable condition (e.g., leak, crack, missing, loose, out of tolerance).");

    if (hasLocation) score += 25;
    else feedback.push(onlyRepeated
      ? "Say which one: a part a unit has many of (fin, bolt, radiator, bushing) needs a position or number, e.g., radiator #2, third row."
      : "Say where: the feature, side, phase, or position number.");

    if (hasMeasurement) score += 25;
    else feedback.push("Add how much: a measured value with units, or a count (e.g., 2.5 mm, qty 3, 4 of 12 bolts, 1 drop per 10 min).");

    if (words.length >= CFG.min_words && words.length <= CFG.max_words) score += 20;
    else if (words.length < CFG.min_words)
      feedback.push(`Too short to act on (${words.length} words). Aim for ${CFG.min_words}-${CFG.max_words}.`);
    else
      feedback.push(`Long (${words.length} words). Keep the description to the observation; put history and context in the body of the report.`);

    if (vague.length && !conditions.length) {
      score -= 20;
      feedback.push(`Vague wording (${vague.join(", ")}) does not tell the reader what was seen. Replace it with the actual condition.`);
    }
    if (cause.length) {
      score -= 25;
      feedback.push(`Speculates about cause (${cause.join(", ")}). Record only what you observed; root cause belongs to the investigation.`);
    }

    score = Math.max(0, Math.min(100, score));
    if (!feedback.length) feedback.push("Clear, specific, observation-only. Good to submit.");

    return {
      text: clean, score, grade: grade(score),
      has_condition: conditions.length > 0, has_location: hasLocation,
      has_measurement: hasMeasurement, vague_terms: vague,
      cause_speculation: cause, feedback,
    };
  }

  function keywordClassify(text, topK = 3) {
    const lower = (text || "").toLowerCase();
    const hits = Object.entries(CFG.categories).map(([cat, kws]) => [cat, findTerms(lower, kws).length]);
    const total = hits.reduce((s, [, n]) => s + n, 0);
    if (total === 0) return [];
    // Stable sort keeps declaration order on ties, matching Python's sorted().
    return hits
      .sort((a, b) => b[1] - a[1])
      .slice(0, topK)
      .filter(([, n]) => n > 0)
      .map(([cat, n]) => [cat, n / total]);
  }

  // ---- Controlled-document citations (mirrors ncr_assistant/retrieval.py) ----
  const STOP = new Set(CFG.stopwords);
  const DSTOP = new Set(CFG.domain_stopwords);

  function stem(w) {
    for (const suf of ["ing", "ed", "es", "s"]) {
      if (w.endsWith(suf) && w.length - suf.length >= 3) {
        if (suf === "s" && w.endsWith("ss")) return w;
        return w.slice(0, -suf.length);
      }
    }
    return w;
  }

  function tokenize(text) {
    const words = (text || "").toLowerCase().match(/[a-z0-9]+/g) || [];
    return words.filter((w) => !STOP.has(w) && !DSTOP.has(w) && w.length > 1).map(stem);
  }

  const cite = (c) => `${c.doc_id} Rev ${c.revision} §${c.section}`;
  // Python compares strings by code point; so does "<" on JS strings.
  const cmp = (a, b) => (a < b ? -1 : a > b ? 1 : 0);

  function makeIndex(clauses) {
    const docs = clauses.map((c) => tokenize(`${c.title} ${c.title} ${c.text}`));
    const n = docs.length;
    const df = new Map();
    for (const toks of docs) for (const t of new Set(toks)) df.set(t, (df.get(t) || 0) + 1);
    const idf = new Map();
    for (const [t, d] of df) idf.set(t, Math.log((n + 1) / (d + 1)) + 1);

    function vector(tokens) {
      const tf = new Map();
      for (const t of tokens) if (idf.has(t)) tf.set(t, (tf.get(t) || 0) + 1);
      const vec = new Map();
      for (const [t, c] of tf) vec.set(t, c * idf.get(t));
      let sq = 0;
      for (const v of vec.values()) sq += v * v;
      const norm = Math.sqrt(sq);
      const out = new Map();
      if (norm) for (const [t, v] of vec) out.set(t, v / norm);
      return out;
    }

    const vectors = docs.map(vector);

    function search(query, k, minScore) {
      const q = vector(tokenize(query));
      if (!q.size) return [];
      let hits = clauses.map((c, i) => {
        let s = 0;
        for (const [t, w] of q) s += w * (vectors[i].get(t) || 0);
        return { clause: c, score: s };
      });
      hits = hits.filter((h) => h.score >= minScore);
      hits.sort((a, b) => b.score - a.score || cmp(a.clause.doc_id, b.clause.doc_id)
                          || cmp(a.clause.section, b.clause.section));
      return hits.slice(0, k);
    }
    return { clauses, search };
  }

  const isCriterion = (c) => c.doc_id === CFG.criteria_doc && CFG.criteria_sections.some((p) => c.section.startsWith(p));
  const isCode = (c) => c.doc_id === CFG.code_doc && c.section.startsWith(CFG.code_section);
  const codeOf = (c) => c.title.split(/\s+/)[0];
  const codeTargets = (c) => {
    const parts = c.text.split("Criteria:");
    return [...parts[parts.length - 1].matchAll(/§(\d+\.\d+)/g)].map((m) => m[1]);
  };

  const CRITERIA = new Map(CFG.clauses.filter(isCriterion).map((c) => [c.section, c]));
  const CITE_INDEX = makeIndex(CFG.clauses.filter((c) => isCriterion(c) || isCode(c)));

  function findCitations(description, k = 3, minScore = CFG.min_score) {
    const best = new Map();
    for (const hit of CITE_INDEX.search(description, CITE_INDEX.clauses.length, minScore)) {
      const c = hit.clause;
      const [targets, via] = isCriterion(c) ? [[c.section], null] : [codeTargets(c), codeOf(c)];
      for (const sec of targets) {
        if (!CRITERIA.has(sec)) continue;
        const cur = best.get(sec);
        if (!cur || hit.score > cur.score) best.set(sec, { clause: CRITERIA.get(sec), score: hit.score, via_code: via });
      }
    }
    return [...best.values()]
      .sort((a, b) => b.score - a.score || cmp(a.clause.section, b.clause.section))
      .slice(0, k);
  }

  // ---- Release gate (mirrors ncr_assistant/gate.py) ----
  const UNKNOWN = CFG.unknown_ref;
  const EXTENT = CFG.extent_patterns.map((p) => new RegExp(p));
  const TESTS = CFG.test_result_patterns.map((p) => new RegExp(p, "g"));

  const hasExtent = (r) => r.has_measurement || EXTENT.some((p) => p.test(r.text.toLowerCase()));

  function outsideVisualScope(text) {
    const lower = (text || "").toLowerCase();
    const out = [];
    for (const p of TESTS) for (const m of lower.matchAll(p)) out.push(m[0]);
    return out;
  }

  // Component-aware eligibility (mirrors gate.py profiles).
  const alt = (terms) => (terms.length ? new RegExp("\\b(?:" + terms.join("|") + ")") : null);
  const PROFILES = CFG.profiles.map((p) => ({
    ...p,
    universal: p.subject.includes(".*"),
    subj: p.subject.includes(".*") ? null : alt(p.subject),
    cond: alt(p.conditions),
    excl: alt(p.exclude),
    ctx: alt(p.context || []),
  }));
  const contextOk = (p, text) => p.ctx === null || p.ctx.test(text);

  function missingContext(component, description) {
    const desc = description.toLowerCase();
    const both = `${component} ${description}`.toLowerCase();
    return PROFILES.filter((p) => subjectMatches(p, both) && p.cond && p.cond.test(desc)
      && !(p.excl && p.excl.test(both)) && !contextOk(p, both));
  }
  const subjectMatches = (p, text) => p.universal || (p.subj !== null && p.subj.test(text));

  function eligibleProfiles(component, description) {
    const desc = description.toLowerCase();
    const both = `${component} ${description}`.toLowerCase();
    const out = PROFILES.filter((p) => subjectMatches(p, both) && p.cond && p.cond.test(desc)
      && !(p.excl && p.excl.test(both)) && contextOk(p, both));
    const specific = out.filter((p) => !p.universal);
    return specific.length ? specific : out;
  }

  function excludedByMaterial(component, description) {
    const desc = description.toLowerCase();
    const both = `${component} ${description}`.toLowerCase();
    const out = [];
    for (const p of PROFILES) {
      if (p.cond && p.cond.test(desc) && p.excl) {
        const m = both.match(p.excl);
        if (m) out.push([p.section, m[0]]);
      }
    }
    return out;
  }

  function relatedProfile(component, description) {
    const comp = component.toLowerCase();
    const both = `${component} ${description}`.toLowerCase();
    let best = null, bestHits = 0;
    for (const p of PROFILES) {
      if (p.universal || !subjectMatches(p, comp) || (p.excl && p.excl.test(both))) continue;
      const hits = p.subject.filter((t) => new RegExp("\\b(?:" + t + ")").test(both)).length;
      if (hits > bestHits) { best = p; bestHits = hits; }
    }
    return best;
  }

  function parseRequirementRef(ref) {
    const m = ref.toLowerCase().match(/(?:qp-?104\s*(?:rev\s*\w+\s*)?)?§?\s*(\d+\.\d+)/);
    return m ? m[1] : null;
  }

  function evaluate(description, component = "", requirementRef = "") {
    const report = checkDescription(description);
    const reasons = [];

    if (report.cause_speculation.length)
      reasons.push("Speculates about cause (QP-101 §5.2). Record only what was observed.");
    if (!report.has_condition) reasons.push("No observable condition stated (QP-101 §4.3).");
    if (!report.has_location) reasons.push("Location not stated (QP-101 §4.2).");
    if (!hasExtent(report)) reasons.push("Quantity or extent not stated (QP-101 §4.4).");
    if (report.grade !== "Actionable" && !reasons.length)
      reasons.push(`Description graded ${report.grade} (QP-101 §5).`);

    if (!component.trim()) reasons.push("Component not named (QP-101 §4.1).");

    const ranked = keywordClassify(description);
    const category = ranked.length ? ranked[0][0] : null;
    const [code, allowed] = category && CFG.category_codes[category] ? CFG.category_codes[category] : [null, []];
    let citation = null;
    let ref = UNKNOWN;
    let related = null;

    if (requirementRef.trim()) {
      const sec = parseRequirementRef(requirementRef);
      if (sec !== null && CRITERIA.has(sec)) {
        ref = cite(CRITERIA.get(sec));
        if (allowed.length && !allowed.includes(sec))
          reasons.push(`Cited ${ref} does not match defect code ${code} (expected §${allowed.join(" or §")}). Confirm the reference.`);
      } else {
        reasons.push(`Requirement reference '${requirementRef.trim()}' is not a QP-104 Rev C acceptance criterion (QP-101 §4.5).`);
      }
    } else {
      const scope = outsideVisualScope(description);
      if (scope.length) {
        reasons.push(`Describes a test or measurement result (${[...new Set(scope)].join(", ")}); QP-104 Rev C covers visual inspection only (§1). Requirement reference set to 'Unknown — needs review' (QP-101 §7.2).`);
      } else {
        const eligible = eligibleProfiles(component, description);
        const scores = new Map(findCitations(description, CRITERIA.size, 0.0).map((c) => [c.clause.section, c]));
        const sc = (p) => (scores.has(p.section) ? scores.get(p.section).score : 0.0);
        const rankedEl = [...eligible].sort((a, b) => sc(b) - sc(a) || cmp(a.section, b.section));
        const top = rankedEl[0];
        if (!eligible.length) {
          const stageBlocked = missingContext(component, description);
          const rel = stageBlocked.length ? stageBlocked[0] : relatedProfile(component, description);
          const notes = excludedByMaterial(component, description).map(([sec, mat]) => `§${sec} ${CRITERIA.get(sec).title} does not apply to ${mat}`)
            .concat(stageBlocked.map((p) => `§${p.section} applies only at crating, shipment, transit or receipt, and no inspection stage is stated`));
          const why = notes.length ? " (" + notes.join("; ") + ")" : "";
          if (rel) {
            related = cite(CRITERIA.get(rel.section));
            reasons.push(`No QP-104 criterion covers this condition on this component${why}. ${related} is related guidance only; no acceptance criterion confirmed. Requirement reference set to 'Unknown — needs review' (QP-101 §7.2).`);
          } else {
            reasons.push(`No QP-104 criterion matches both the component and the observed condition${why}. Requirement reference set to 'Unknown — needs review' (QP-101 §7.2).`);
          }
        } else if (rankedEl.length > 1 && sc(top) <= sc(rankedEl[1])) {
          reasons.push(`Ambiguous: ${rankedEl.slice(0, 2).map((p) => "§" + p.section).join(" and ")} both fit equally. Requirement reference set to 'Unknown — needs review' (QP-101 §7.2).`);
        } else {
          const c = CRITERIA.get(top.section);
          const f = scores.get(top.section);
          citation = { clause: c, score: f ? f.score : 0.0, via_code: f ? f.via_code : null };
          ref = cite(c);
        }
      }
    }

    return {
      status: reasons.length ? "Needs inspector review" : "Ready to submit",
      requirement_ref: ref, defect_code: code, category, citation, report, reasons,
      related_guidance: related,
    };
  }

  return { checkDescription, keywordClassify, findCitations, evaluate, cite };
}

if (typeof module !== "undefined") module.exports = { makeEngine };
