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


def rule_check(concept):
    text = " ".join(str(v) for v in concept.values()).lower()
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
formula", no disparaging competitors. Lean on NOHO's real edge: named clinicians, labs-first
intake ($149 Peptide Readiness Panel), its own pharmacy, concierge support. Sound human and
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


def review(concept, context):
    prompt = f"""You are a cautious healthcare advertising compliance reviewer (FDA/FTC rules,
Meta's prescription-drug ad policy, 2026 FDA warning letters on compounded-drug telehealth ads).

CONTEXT:
{context}

AD CONCEPT:
{json.dumps(concept, indent=1)}

Judge it. Return ONLY a JSON object:
- "verdict": "pass", "revise" or "fail"
- "issues": list of short specific problems (empty if pass)
- "revised": if verdict is "revise", the full corrected concept with the same keys; else null
- "needs_human": short note on anything a human (legal/medical/brand) must still confirm, or null"""
    return parse_json(analyze.ask(SYNTH_MODEL, prompt, 6000))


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
    ap.add_argument("--per-angle", type=int, default=3, help="concepts per angle per product line")
    args = ap.parse_args()

    analyze.client = analyze.Anthropic()
    context = Path("noho_context.md").read_text()
    insights = (DATA / "insights.md").read_text()

    # 1. GENERATE
    concepts = []
    for angle in ANGLES:
        for line in PRODUCT_LINES:
            print(f"Writing: {angle} / {line}")
            try:
                for c in generate(angle, line, args.per_angle, insights, context):
                    concepts.append({"angle": angle, "product_line": line, **c})
            except Exception as e:
                print(f"  skipped ({e.__class__.__name__})")
    print(f"\n{len(concepts)} concepts written")

    # 2-4. RULE CHECK → REVIEW → REVISE (once)
    kept = []
    for i, c in enumerate(concepts, 1):
        status = []
        hits = rule_check(c)
        if hits:
            status.append(f"rule check caught: {', '.join(hits)}")
        try:
            r = review(c, context)
        except Exception:
            print(f"  [{i}] review failed, dropping")
            continue
        if r["verdict"] == "revise" and r.get("revised"):
            new = {"angle": c["angle"], "product_line": c["product_line"], **r["revised"]}
            hits2 = rule_check(new)
            r2 = review(new, context)
            status.append("revised: " + "; ".join(r.get("issues", []))[:200])
            c, r = new, r2
            if hits2:
                r["verdict"] = "fail"
        if r["verdict"] != "pass" or rule_check(c):
            print(f"  [{i}] ✗ {r['verdict']}: {'; '.join(r.get('issues', []))[:90]}")
            continue
        c["compliance_notes"] = " | ".join(status) or "passed first time"
        c["needs_human_review"] = r.get("needs_human") or ""
        kept.append(c)
        print(f"  [{i}] ✓ pass{' (after revision)' if any(s.startswith('revised') for s in status) else ''}")
    print(f"\n{len(kept)}/{len(concepts)} concepts passed compliance")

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
    print(f"\nSaved data/ad_concepts.md (top 10) and data/ad_concepts.csv (all {len(kept)})")
    print(f"Total cost of this run: ${cost:.3f}")


if __name__ == "__main__":
    main()
