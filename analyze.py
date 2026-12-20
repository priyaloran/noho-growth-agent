"""
Step 3 of the growth agent: turn raw ads + landing pages into insights.

1. TAG (Claude Haiku, cheap): reads every ad and labels its angle, hook,
   offer, CTA, product category and compliance risk.
2. SCORE (plain Python, free): ranks angles by how long their ads run and
   how many versions brands make. Long-running + many versions = working.
3. SYNTHESIZE (Claude Sonnet, smarter): reads the scores, the top ads and the
   landing pages, and writes what's working and how it maps to NOHO's
   metabolic and recovery products.

Run it (after scrape_ads.py and landing_pages.py):
    python analyze.py

Output: data/ads_tagged.csv, data/angle_scores.csv, data/insights.md
Uses your API key; prints the exact cost at the end.
"""

import csv
import json
import os
import re
from collections import defaultdict
from pathlib import Path

from anthropic import Anthropic
from dotenv import load_dotenv

load_dotenv()
DATA = Path("data")
TAG_MODEL = "claude-haiku-5-5"
SYNTH_MODEL = "claude-sonnet-5-5"
# $ per million tokens (input, output), from Anthropic's pricing page, Dec 2026
PRICES = {TAG_MODEL: (0.10, 0.50), SYNTH_MODEL: (2.00, 10.00)}

ANGLES = [
    "clinician-led", "transformation/results", "price/value", "convenience/speed",
    "social proof/reviews", "celebrity", "creator/UGC", "education/myth-busting",
    "transparency/no hidden fees", "insurance/coverage", "empathy/no shame",
    "science/labs/data", "seasonal/promo", "other",
]
CATEGORIES = [
    "metabolic/weight", "recovery", "sexual wellness", "hair", "mood/sleep",
    "skin", "longevity/energy", "hormones/testosterone", "other",
]

client = None  # created in main() once we know the key is there
spend = defaultdict(lambda: [0, 0])  # model -> [input tokens, output tokens]


def ask(model, prompt, max_tokens):
    msg = client.messages.create(model=model, max_tokens=max_tokens,
                                 messages=[{"role": "user", "content": prompt}])
    spend[model][0] += msg.usage.input_tokens
    spend[model][1] += msg.usage.output_tokens
    # Newer models may "think" first and return a thinking block before the
    # answer, so keep only the text blocks.
    return "".join(b.text for b in msg.content if b.type == "text")


def parse_json(text):
    """Claude sometimes wraps JSON in ```json fences; strip them."""
    m = re.search(r"\[.*\]|\{.*\}", text, re.S)
    return json.loads(m.group(0))


def tag_ads(ads, batch_size=10):
    tagged = []
    for i in range(0, len(ads), batch_size):
        batch = ads[i:i + batch_size]
        items = "\n\n".join(
            f"AD {j}\nBrand: {a['competitor']}\nAdvertiser page: {a['advertiser']}\n"
            f"Landing page: {a['landing_page'][:120]}\nFull card text:\n{a['card_text'][:1500]}"
            for j, a in enumerate(batch)
        )
        prompt = f"""You are a performance-marketing analyst. Tag each Meta ad below.
Ignore the Ad Library metadata (Library ID, dates, platforms) and legal disclaimers;
focus on the actual ad message.

For each ad return an object with:
- "i": the AD number
- "hook": the opening line or main message, max 15 words, in your own words if needed
- "angle": the ONE main persuasion angle, from {ANGLES}
- "secondary_angle": another angle from the same list, or null
- "offer": the offer or price shown, or null
- "cta": the call to action, or null
- "category": from {CATEGORIES}
- "format_guess": "video", "image", "carousel" or "unknown"
- "compliance_risk": "low", "medium" or "high" for a telehealth/compounded-drug ad
- "risk_reason": short reason, or null

Return ONLY a JSON array, no other text.

{items}"""
        try:
            rows = parse_json(ask(TAG_MODEL, prompt, 8000))
        except Exception as e:
            print(f"  batch {i // batch_size + 1}: couldn't read Claude's answer ({e}); skipping")
            continue
        for r in rows:
            j = r.pop("i", None)
            if isinstance(j, int) and j < len(batch):
                tagged.append({**{k: batch[j][k] for k in
                                  ("competitor", "advertiser", "days_running", "versions",
                                   "landing_page", "ad_url")}, **r})
        print(f"  tagged {min(i + batch_size, len(ads))}/{len(ads)}")
    return tagged


def score_angles(tagged):
    """Proxy for 'what's working': run time (profitable ads stay on) and
    versions (brands make more versions of ideas that work)."""
    s = defaultdict(lambda: {"ads": 0, "days": [], "versions": 0, "brands": set()})
    for t in tagged:
        g = s[t["angle"]]
        g["ads"] += 1
        g["days"].append(int(t["days_running"] or 0))
        g["versions"] += int(t["versions"] or 1)
        g["brands"].add(t["competitor"])
    rows = []
    for angle, g in s.items():
        avg = sum(g["days"]) / len(g["days"])
        rows.append({
            "angle": angle, "ads": g["ads"], "avg_days": round(avg, 1), "max_days": max(g["days"]),
            "ads_60_plus_days": sum(d >= 60 for d in g["days"]), "total_versions": g["versions"],
            "brands": ", ".join(sorted(g["brands"])),
            # simple blended score: long-running ads count most, versions add weight
            "score": round(sum(min(d, 180) for d in g["days"]) / 30 + g["versions"] * 0.5, 1),
        })
    return sorted(rows, key=lambda r: -r["score"])


def synthesize(scores, tagged, pages, context):
    top_ads = sorted(tagged, key=lambda t: -int(t["days_running"] or 0))[:25]
    page_summ = [{k: p.get(k) for k in ("competitor", "page", "longest_ad_days", "headline", "subheads",
                                         "ctas", "prices", "quiz_funnel", "trust_signals")}
                 for p in pages if not str(p.get("headline", "")).startswith(("ERROR", "www."))]
    prompt = f"""You are a growth strategist helping a candidate answer a take-home from NOHO's CEO.

NOHO CONTEXT:
{context}

ANGLE SCORES (higher = more ads running longer, with more versions):
{json.dumps(scores, indent=1)}

TOP 25 LONGEST-RUNNING COMPETITOR ADS (tagged):
{json.dumps(top_ads, indent=1)}

LANDING PAGE BREAKDOWNS:
{json.dumps(page_summ, indent=1)[:12000]}

Write a concise markdown report with these sections:
1. **What's working** - the 3-5 highest-performing angles, each with evidence
   (brand, days running, versions) and WHY it likely works.
2. **Landing page patterns** - what the winning funnels have in common.
3. **Mapping to NOHO** - for METABOLIC/WEIGHT and RECOVERY, which proven angles
   NOHO should adapt, how NOHO's edge (clinicians, labs-first, own pharmacy,
   concierge care) makes each angle stronger, and which angles NOHO should AVOID
   for compliance or brand reasons.
4. **Top campaign angles for NOHO** - ranked list of 5, one line each.
5. **Caveats** - limits of this data (proxy metrics, missing brands, etc.).
Be specific and evidence-based. No fluff. Under 900 words."""
    return ask(SYNTH_MODEL, prompt, 8000)


def main():
    if not os.getenv("ANTHROPIC_API_KEY") or "paste-your-key" in os.getenv("ANTHROPIC_API_KEY", ""):
        raise SystemExit("No API key found. Put ANTHROPIC_API_KEY=... in your .env file.")

    global client
    client = Anthropic()
    ads = json.loads((DATA / "ads.json").read_text())
    pages = json.loads((DATA / "landing_pages.json").read_text())
    context = Path("noho_context.md").read_text()

    # Skip ads that aren't competitor brands (e.g. a name collision)
    ads = [a for a in ads if a["competitor"] != "NOHO"]
    print(f"1/3 Tagging {len(ads)} ads with {TAG_MODEL}...")
    tagged = tag_ads(ads)

    with open(DATA / "ads_tagged.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(tagged[0].keys()), extrasaction="ignore")
        w.writeheader()
        w.writerows(tagged)

    print("2/3 Scoring angles...")
    scores = score_angles(tagged)
    with open(DATA / "angle_scores.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(scores[0].keys()))
        w.writeheader()
        w.writerows(scores)
    for r in scores[:6]:
        print(f"    {r['angle']:<28} score {r['score']:>6}  ads {r['ads']:>3}  avg {r['avg_days']} days")

    print(f"3/3 Writing insights with {SYNTH_MODEL}...")
    (DATA / "insights.md").write_text(synthesize(scores, tagged, pages, context))

    cost = sum(i / 1e6 * PRICES[m][0] + o / 1e6 * PRICES[m][1] for m, (i, o) in spend.items())
    print("\nSaved data/ads_tagged.csv, data/angle_scores.csv, data/insights.md")
    for m, (i, o) in spend.items():
        print(f"  {m}: {i:,} input + {o:,} output tokens")
    print(f"  Total cost of this run: ${cost:.3f}")


if __name__ == "__main__":
    main()
