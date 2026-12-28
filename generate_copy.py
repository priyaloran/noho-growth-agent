"""
Step 5 of the growth agent: the ad copy loop.

    GENERATE  →  RULE CHECK  →  COMPLIANCE REVIEW  →  REVISE  →  SCORE  →  PICK TOP 10
   (Sonnet)     (Python, free)     (Sonnet)          (Sonnet)   (Haiku)

1. GENERATE: Claude writes ad concepts for each of NOHO's 5 campaign angles,
   for metabolic/weight and recovery: a Meta ad + an organic/creator hook.
2. RULE CHECK: a fast keyword filter catches phrases that are never OK
   ("FDA-approved", "guaranteed", "lose X lbs"...).
3. COMPLIANCE REVIEW: Claude acts as a cautious reviewer and returns
   pass / revise / fail with reasons.
4. REVISE: anything marked "revise" is rewritten once and re-checked.
5. SCORE: each surviving concept is scored against the patterns that
   competitor data says work (from data/insights.md).
6. PICK: top 10, at most 2 per angle, so the set stays varied.

Anything a human must still decide is flagged as NEEDS HUMAN REVIEW.

Run it (after analyze.py):
    python generate_copy.py
    python generate_copy.py --per-angle 2     # smaller, cheaper test run

Output: data/ad_concepts.md, data/ad_concepts.csv. Prints the cost.
"""

import argparse
import csv
import json
import re
from pathlib import Path

from analyze import PRICES, SYNTH_MODEL, TAG_MODEL, parse_json, spend
import analyze

DATA = Path("data")

ANGLES = [
    "Labs first, not guesswork",
    "Meet your clinician",
    "What members say about the care",
    "Peptides, explained honestly",
    "Here's exactly how it works (and what it includes)",
]
PRODUCT_LINES = ["metabolic/weight", "recovery"]

# Phrases that should never ship in a compounded-peptide telehealth ad.
BANNED = [
    r"fda[- ]approved", r"fda[- ]cleared", r"guarantee", r"lose \d+", r"\d+\s?(lbs|pounds|kg)",
    r"\d+%\s?(of )?(your )?body ?weight", r"in (just )?\d+ (days|weeks)", r"fast(est)? results",
    r"same as (ozempic|wegovy|mounjaro|zepbound)", r"generic (ozempic|wegovy|semaglutide)",
    r"\bcure", r"miracle", r"before (and|&) after", r"personali[sz]ed formula",
    r"no side effects", r"risk[- ]free", r"cheapest", r"lowest price", r"\bdoctor[- ]recommended",
]


# Saying a drug is NOT FDA-approved is the honest, required disclosure, so
# remove negated phrases before checking (otherwise the disclaimer gets flagged).
NEGATED = re.compile(
    r"\b(not|never|isn't|aren't|is not|are not|has not been|have not been|haven't been|hasn't been)"
    r"[\s-]+(been\s+)?(evaluated\s+or\s+)?(fda[- ](approved|cleared)|approved\s+(or\s+evaluated\s+)?by\s+the\s+fda)"
)


def rule_check(concept):
    text = " ".join(str(v) for v in concept.values()).lower().replace("’", "'")
    text = NEGATED.sub(" ", text)
    return [p for p in BANNED if re.search(p, text)]


def generate(angle, line, n, insights, context):
    prompt = f"""You are a senior performance copywriter for NOHO, a premium, clinician-led
peptide telehealth company. Write {n} distinct ad concepts.

ANGLE: {angle}
PRODUCT LINE: {line}

NOHO CONTEXT AND COMPLIANCE RULES:
{context}

WHAT COMPETITOR DATA SAYS WORKS (and what to avoid):
{insights[:6000]}

Rules: no outcome or weight-loss numbers, no speed or timeframe claims, never imply compounded
peptides are FDA-approved or equivalent to brand drugs, no before/after, no "personalized
formula", no disparaging competitors. Lean on NOHO's real edge: named clinicians who review
your labs (Elite), LegitScript certification, its own pharmacy, transparent public pricing,
concierge support. Recovery peptides are "coming soon": never promote them as available. Sound human and
premium, not hypey. Vary the hooks: question, stat-free observation, story, myth-bust, etc.

For each concept return:
- "hook": first line that stops the scroll (max 12 words)
- "primary_text": the Meta ad body (2-4 short sentences)
- "headline": Meta headline (max 8 words)
- "cta": button text
- "visual": what the image or video shows (1-2 sentences)
- "creator_hook": a 1-2 sentence opening for an organic TikTok/creator version
- "landing_page_match": which page/section of NOHO's funnel this should point to

Return ONLY a JSON array of {n} objects."""
    return parse_json(analyze.ask(SYNTH_MODEL, prompt, 8000))


def review_batch(batch, context):
    """Review several concepts in one call (cheaper than one call each)."""
    items = "\n\n".join(f"CONCEPT {i}\n{json.dumps(c, indent=1)}" for i, c in enumerate(batch))
    prompt = f"""You are a healthcare advertising compliance reviewer (FDA/FTC rules, Meta's
prescription-drug ad policy, 2026 FDA warning letters on compounded-drug telehealth ads).

CONTEXT AND RULES:
{context}

How to judge (be precise, not paranoid):
- "pass": no clear rule violation. Softer concerns (e.g. a claim legal should
  double-check, wording a clinician should confirm) still PASS; put them in "needs_human".
- "revise": a specific, fixable violation (e.g. a speed claim, an implied outcome,
  implying FDA approval). Give the corrected concept in "revised".
- "fail": the core idea itself can't be made compliant.

{items}

Return ONLY a JSON array, one object per concept:
[{{"i": 0, "verdict": "pass|revise|fail", "issues": ["..."], "revised": {{...same keys...}} or null,
  "needs_human": "short note or null"}}]"""
    return parse_json(analyze.ask(SYNTH_MODEL, prompt, 12000))


def score(concepts, insights):
    items = "\n\n".join(f"CONCEPT {i}\n{json.dumps(c)}" for i, c in enumerate(concepts))
    prompt = f"""Score each NOHO ad concept 1-5 on:
- "hook": would it stop the scroll?
- "proven_pattern": does it use a pattern competitor data shows lasts (see insights)?
- "differentiation": does it use NOHO's real edge (clinicians, labs, own pharmacy, care)?
- "clarity": is the offer/next step obvious?
- "brand_fit": premium, trustworthy, non-hypey?

INSIGHTS:
{insights[:5000]}

{items}

Return ONLY a JSON array: [{{"i": 0, "hook": n, "proven_pattern": n, "differentiation": n,
"clarity": n, "brand_fit": n, "why": "one short sentence"}}, ...]"""
    return parse_json(analyze.ask(TAG_MODEL, prompt, 8000))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-angle", type=int, default=2, help="concepts per angle per product line")
    ap.add_argument("--reuse", action="store_true",
                    help="skip writing new concepts; re-review the ones saved last run")
    args = ap.parse_args()

    analyze.client = analyze.Anthropic()
    context = Path("noho_context.md").read_text()
    insights = (DATA / "insights.md").read_text()

    # 1. GENERATE (or reuse last run's concepts so you don't pay twice)
    raw_path = DATA / "concepts_raw.json"
    concepts = json.loads(raw_path.read_text()) if args.reuse and raw_path.exists() else []
    for angle in ([] if concepts else ANGLES):
        for line in PRODUCT_LINES:
            print(f"Writing: {angle} / {line}")
            try:
                for c in generate(angle, line, args.per_angle, insights, context):
                    concepts.append({"angle": angle, "product_line": line, **c})
            except Exception as e:
                print(f"  skipped ({e.__class__.__name__})")
    raw_path.write_text(json.dumps(concepts, indent=1))
    print(f"\n{len(concepts)} concepts ready (saved to data/concepts_raw.json)")

    # 2-4. RULE CHECK → REVIEW → REVISE (up to 2 rounds), reviewed 5 at a time
    pending = [{**c, "history": []} for c in concepts]
    kept, dropped = [], []
    for round_no in (1, 2, 3):
        if not pending:
            break
        print(f"\nCompliance round {round_no}: reviewing {len(pending)} concepts")
        next_round = []
        for b in range(0, len(pending), 5):
            batch = pending[b:b + 5]
            clean = [{k: v for k, v in c.items() if k != "history"} for c in batch]
            try:
                results = {r.get("i"): r for r in review_batch(clean, context)}
            except Exception as e:
                print(f"  review batch failed ({e.__class__.__name__}); dropping {len(batch)}")
                dropped += [{**c, "verdict": "error", "issues": "review failed"} for c in batch]
                continue
            for j, c in enumerate(batch):
                r = results.get(j, {"verdict": "error", "issues": ["no answer"]})
                hits = rule_check({k: v for k, v in c.items() if k != "history"})
                issues = list(r.get("issues") or []) + [f"rule check: {h}" for h in hits]
                verdict = r.get("verdict")
                if verdict == "pass" and hits:
                    verdict = "revise"  # the keyword filter overrides a pass
                if verdict == "pass":
                    c["compliance_notes"] = " | ".join(c["history"]) or "passed first time"
                    c["needs_human_review"] = r.get("needs_human") or ""
                    kept.append(c)
                    print(f"  ✓ pass  {c['hook'][:60]}")
                elif verdict == "revise" and r.get("revised") and round_no < 3:
                    new = {"angle": c["angle"], "product_line": c["product_line"], **r["revised"],
                           "history": c["history"] + [f"round {round_no} fixed: " + "; ".join(issues)[:200]]}
                    next_round.append(new)
                    print(f"  ↻ revise {c['hook'][:50]} → {'; '.join(issues)[:60]}")
                else:
                    dropped.append({**c, "verdict": verdict, "issues": "; ".join(issues)})
                    print(f"  ✗ {verdict}  {c['hook'][:50]} → {'; '.join(issues)[:60]}")
        pending = next_round
    print(f"\n{len(kept)}/{len(concepts)} concepts passed compliance")

    # Audit trail: every concept and what happened to it (useful for the Loom)
    with open(DATA / "compliance_log.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["result", "angle", "product_line", "hook", "verdict_or_history", "issues_or_needs_human"])
        for c in kept:
            w.writerow(["kept", c["angle"], c["product_line"], c["hook"], c["compliance_notes"], c["needs_human_review"]])
        for c in dropped:
            w.writerow(["dropped", c.get("angle"), c.get("product_line"), c.get("hook"), c.get("verdict"), c.get("issues")])
    if not kept:
        print("Nothing passed. See data/compliance_log.csv for why. (Skipping scoring to save money.)")
        return

    # 5. SCORE
    scores = score(kept, insights)
    for s in scores:
        i = s.pop("i", None)
        if isinstance(i, int) and i < len(kept):
            dims = ["hook", "proven_pattern", "differentiation", "clarity", "brand_fit"]
            kept[i]["score"] = sum(int(s.get(d, 0)) for d in dims)
            kept[i]["score_breakdown"] = ", ".join(f"{d} {s.get(d)}" for d in dims)
            kept[i]["score_why"] = s.get("why", "")

    # 6. PICK top 10, max 2 per angle
    for c in kept:
        c.pop("history", None)
    ranked = sorted(kept, key=lambda c: -c.get("score", 0))
    top, per = [], {}
    for c in ranked:
        if per.get(c["angle"], 0) < 2:
            top.append(c)
            per[c["angle"]] = per.get(c["angle"], 0) + 1
        if len(top) == 10:
            break

    fields = ["score", "angle", "product_line", "hook", "primary_text", "headline", "cta", "visual",
              "creator_hook", "landing_page_match", "score_breakdown", "score_why",
              "compliance_notes", "needs_human_review"]
    with open(DATA / "ad_concepts.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(ranked)

    md = ["# NOHO ad concepts: top 10\n",
          f"Generated {len(concepts)} concepts → {len(kept)} passed compliance → top 10 shown "
          "(max 2 per angle). Full list in ad_concepts.csv.\n"]
    for n, c in enumerate(top, 1):
        md.append(f"## {n}. {c['hook']}  \n*{c['angle']} · {c['product_line']} · score {c.get('score', '?')}/25*\n")
        md.append(f"**Primary text:** {c['primary_text']}  \n**Headline:** {c['headline']}  \n"
                  f"**CTA:** {c['cta']}  \n**Visual:** {c['visual']}  \n"
                  f"**Creator/organic hook:** {c['creator_hook']}  \n**Points to:** {c['landing_page_match']}\n")
        md.append(f"*Why it scores:* {c.get('score_why', '')}  \n*Compliance:* {c['compliance_notes']}")
        if c["needs_human_review"]:
            md.append(f"  \n**NEEDS HUMAN REVIEW:** {c['needs_human_review']}")
        md.append("\n")
    (DATA / "ad_concepts.md").write_text("\n".join(md))

    cost = sum(i / 1e6 * PRICES[m][0] + o / 1e6 * PRICES[m][1] for m, (i, o) in spend.items())
    print(f"\nSaved data/ad_concepts.md (top 10) and data/ad_concepts.csv (all {len(kept)} that passed); compliance_log.csv has every concept")
    print(f"Total cost of this run: ${cost:.3f}")


if __name__ == "__main__":
    main()
