"""Rebuild demo/data.json from the files in data/ (run after analyze.py or generate_copy.py)."""
import csv, json, re
from pathlib import Path

D = Path("data")
ads = []
for r in csv.DictReader(open(D / "ads_tagged.csv")):
    a = {k: r[k] for k in ["competitor", "advertiser", "days_running", "versions", "ad_url", "hook", "angle",
                           "offer", "cta", "category", "format_guess", "compliance_risk", "risk_reason"]}
    a["days_running"] = int(float(a["days_running"] or 0))
    a["versions"] = int(float(a["versions"] or 1))
    if not a["ad_url"].startswith("https://"):
        a["ad_url"] = ""
    ads.append(a)

angles = list(csv.DictReader(open(D / "angle_scores.csv")))
for a in angles:
    for k in ["ads", "max_days", "ads_60_plus_days", "total_versions"]:
        a[k] = int(a[k])
    for k in ["avg_days", "score"]:
        a[k] = float(a[k])

log = {r["hook"]: r for r in csv.DictReader(open(D / "compliance_log.csv"))}
stale = re.compile(r"readiness panel|\$149 (peptide )?panel|labs panel", re.I)  # NOHO retired its $149 labs panel in Dec 2026
concepts = []
for r in csv.DictReader(open(D / "ad_concepts.csv")):
    c = {k: r[k] for k in ["score", "angle", "product_line", "hook", "primary_text", "headline", "cta", "visual",
                           "creator_hook", "score_breakdown", "score_why", "compliance_notes", "needs_human_review"]}
    c["score"] = int(c["score"])
    c["history"] = log[r["hook"]]["verdict_or_history"] if r["hook"] in log else c["compliance_notes"]
    c["stale"] = bool(stale.search(" ".join(c[k] for k in ["hook", "primary_text", "headline", "visual", "creator_hook"])))
    concepts.append(c)
concepts.sort(key=lambda c: -c["score"])

lp = list(csv.DictReader(open(D / "landing_pages.csv")))
out = {"ads": ads, "angles": angles, "concepts": concepts,
       "lp": {"pages": len(lp), "quiz": sum(r["quiz_funnel"] == "True" for r in lp),
              "prices": sum(bool(r["prices"].strip()) for r in lp)}}
Path("demo").mkdir(exist_ok=True)
json.dump(out, open("demo/data.json", "w"))
print(f"demo/data.json: {len(ads)} ads, {len(concepts)} concepts ({sum(c['stale'] for c in concepts)} mention the old panel)")
