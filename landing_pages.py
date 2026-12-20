"""
Step 4 of the growth agent: follow each ad to its landing page and
break down how the page is built to convert.

For every unique landing page in data/ads.csv it records:
  headline, subheads, buttons (CTAs), prices shown, whether it's a quiz
  funnel, trust signals (licensed providers, reviews, LegitScript...),
  and saves a full-page screenshot.

Run it (after scrape_ads.py):
    python landing_pages.py
    python landing_pages.py --show     # watch it work

Output: data/landing_pages.csv and screenshots in data/screenshots/
No API key needed.
"""

import argparse
import csv
import re
import time
from pathlib import Path
from urllib.parse import urlparse, urlunparse

from playwright.sync_api import sync_playwright

DATA = Path("data")
SHOTS = DATA / "screenshots"

PRICE_RE = re.compile(r"\$\s?\d{1,4}(?:\.\d{2})?(?:\s?/\s?(?:mo|month|week|wk))?", re.I)
QUIZ_WORDS = ["quiz", "take the assessment", "find your", "am i eligible", "check eligibility",
              "see if you qualify", "answer a few questions", "get matched", "get started"]
TRUST_WORDS = {
    "licensed providers": ["licensed provider", "licensed clinician", "board-certified", "licensed physician"],
    "labs": ["lab test", "bloodwork", "blood test", "biomarker", "lab panel"],
    "pharmacy": ["503a", "503b", "us pharmacy", "u.s. pharmacy", "compounding pharmacy", "licensed pharmacy"],
    "reviews": ["trustpilot", "reviews", "rated", "★", "stars"],
    "legitscript": ["legitscript"],
    "guarantee": ["money-back", "money back", "guarantee", "cancel anytime"],
    "press": ["as seen in", "featured in"],
}


def clean_url(url):
    """Drop tracking junk (?utm_source=...) so the same page isn't visited twice."""
    p = urlparse(url)
    return urlunparse((p.scheme, p.netloc, p.path.rstrip("/") or "/", "", "", ""))


def analyze(page, url):
    page.goto(url, wait_until="domcontentloaded", timeout=30000)
    time.sleep(4)  # let the page finish drawing
    info = page.evaluate(
        """() => {
            const txt = el => (el.innerText || '').trim().replace(/\\s+/g, ' ');
            const visible = el => el.offsetParent !== null;
            return {
              title: document.title,
              h1: [...document.querySelectorAll('h1')].filter(visible).map(txt).filter(Boolean),
              h2: [...document.querySelectorAll('h2')].filter(visible).map(txt).filter(Boolean).slice(0, 8),
              buttons: [...document.querySelectorAll('a, button')].filter(visible).map(txt)
                         .filter(t => t && t.length < 40)
                         .filter(t => /start|get|quiz|eligib|join|book|claim|begin|try|order|shop|see/i.test(t)),
              text: document.body.innerText,
            };
        }"""
    )
    text = info["text"].lower()
    buttons = list(dict.fromkeys(info["buttons"]))[:8]  # unique, keep order
    return {
        "final_url": page.url,
        "page_title": info["title"],
        "headline": (info["h1"] or [""])[0],
        "subheads": " | ".join(info["h2"]),
        "ctas": " | ".join(buttons),
        "prices": " | ".join(dict.fromkeys(m.group(0) for m in PRICE_RE.finditer(info["text"])))[:200],
        "quiz_funnel": any(w in text for w in QUIZ_WORDS),
        "trust_signals": ", ".join(k for k, words in TRUST_WORDS.items() if any(w in text for w in words)),
        "word_count": len(text.split()),
        "page_text": info["text"][:6000],  # for the Claude analysis step later
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--show", action="store_true")
    args = ap.parse_args()

    with open(DATA / "ads.csv", newline="") as f:
        ads = list(csv.DictReader(f))

    # One visit per unique page; remember which ads point at it.
    pages = {}
    for ad in ads:
        if not ad["landing_page"]:
            continue
        key = clean_url(ad["landing_page"])
        entry = pages.setdefault(key, {"url": ad["landing_page"], "competitor": ad["competitor"],
                                       "ads_pointing_here": 0, "longest_ad_days": 0})
        entry["ads_pointing_here"] += 1
        entry["longest_ad_days"] = max(entry["longest_ad_days"], int(ad["days_running"] or 0))

    print(f"{len(pages)} unique landing pages from {len(ads)} ads")
    SHOTS.mkdir(parents=True, exist_ok=True)
    rows = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not args.show)
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        for i, (key, entry) in enumerate(sorted(pages.items(), key=lambda kv: -kv[1]["longest_ad_days"]), 1):
            print(f"[{i}/{len(pages)}] {entry['competitor']}: {key}")
            try:
                row = {**entry, "page": key, **analyze(page, entry["url"])}
                shot = SHOTS / f"{i:02d}_{re.sub(r'[^a-z0-9]+', '_', urlparse(key).netloc.lower())}.png"
                page.screenshot(path=str(shot), full_page=True)
                row["screenshot"] = str(shot)
                print(f"    headline: {row['headline'][:70]}")
                print(f"    quiz: {row['quiz_funnel']}   prices: {row['prices'][:40]}   trust: {row['trust_signals']}")
            except Exception as e:  # one broken page shouldn't stop the run
                print(f"    couldn't load: {e.__class__.__name__}")
                row = {**entry, "page": key, "headline": f"ERROR: {e.__class__.__name__}"}
            rows.append(row)
            time.sleep(2)
        browser.close()

    fields = ["competitor", "page", "longest_ad_days", "ads_pointing_here", "headline", "subheads", "ctas",
              "prices", "quiz_funnel", "trust_signals", "word_count", "final_url", "page_title", "screenshot"]
    with open(DATA / "landing_pages.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    import json
    (DATA / "landing_pages.json").write_text(json.dumps(rows, indent=2, default=str))
    print(f"\nSaved {len(rows)} pages to data/landing_pages.csv (screenshots in data/screenshots/)")


if __name__ == "__main__":
    main()
