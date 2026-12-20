"""
Step 2 of the growth agent: pull each competitor's active Meta ads
from the public Meta Ad Library and rank them by how long they've run.

Why run time? Brands kill ads that lose money. An ad that has been
running 60-90+ days is probably profitable, so it's our best signal
for "what's working" without seeing anyone's private ad data.

Run it:
    python scrape_ads.py                 # all competitors in competitors.csv
    python scrape_ads.py --only "Ro"     # just one, for testing
    python scrape_ads.py --show          # open a visible browser so you can watch

Output: data/ads.csv and data/ads.json (one row per ad).
"""

import argparse
import csv
import json
import re
import time
from datetime import date, datetime
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

from playwright.sync_api import sync_playwright

LIBRARY_URL = (
    "https://www.facebook.com/ads/library/"
    "?active_status=active&ad_type=all&country=US"
    "&q={query}&search_type=keyword_unordered&media_type=all"
)

DATA_DIR = Path("data")
STARTED_RE = re.compile(r"Started running on ([A-Z][a-z]{2} \d{1,2}, \d{4})")
LIBRARY_ID_RE = re.compile(r"Library ID:\s*(\d+)")


def load_competitors(path="competitors.csv", only=None):
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    if only:
        rows = [r for r in rows if r["name"].lower() == only.lower()]
    return rows


def days_running(started: str) -> int:
    start = datetime.strptime(started, "%b %d, %Y").date()
    return (date.today() - start).days


def real_url(href: str) -> str:
    """Meta wraps outbound links as l.facebook.com/l.php?u=<real url>."""
    if "l.facebook.com" in href:
        u = parse_qs(urlparse(href).query).get("u", [""])[0]
        return unquote(u)
    return href


def scroll_to_load(page, max_scrolls=15):
    """The Ad Library loads more ads as you scroll, like a feed."""
    last_height = 0
    for _ in range(max_scrolls):
        page.mouse.wheel(0, 4000)
        time.sleep(1.5)
        height = page.evaluate("document.body.scrollHeight")
        if height == last_height:
            break
        last_height = height


def extract_ads(page, competitor):
    """
    Meta's page code uses scrambled class names that change often, so instead
    of relying on them we find each ad card by the text every card has:
    "Library ID: 123..." and "Started running on <date>".
    """
    # Runs inside the browser: find every "Library ID:" label, then climb up
    # the page structure until we reach the box that holds the whole ad
    # (the smallest box that also has "Started running on" in it).
    cards = page.evaluate(
        """() => {
            const labels = [...document.querySelectorAll('span, div')]
              .filter(el => el.children.length === 0 && el.textContent.includes('Library ID:'));
            const cards = [];
            for (const label of labels) {
              let box = label;
              while (box && !(box.innerText.includes('Started running on')
                              && box.innerText.length > 150)) {
                box = box.parentElement;
              }
              if (!box) continue;
              // stop before a box that has swallowed two ads
              if ((box.innerText.match(/Library ID:/g) || []).length > 1) continue;
              cards.push({
                text: box.innerText,
                links: [...box.querySelectorAll('a')].map(a => a.href),
              });
            }
            return cards;
        }"""
    )
    ads, seen = [], set()
    for card in cards:
        text = card["text"]
        lib = LIBRARY_ID_RE.search(text)
        started = STARTED_RE.search(text)
        if not lib or not started or lib.group(1) in seen:
            continue
        seen.add(lib.group(1))

        links = [real_url(l or "") for l in card["links"]]
        landing = next((l for l in links if l.startswith("http") and "facebook.com" not in l), "")

        # Ad copy = the longest block of text in the card that isn't metadata.
        lines = [l.strip() for l in text.split("\n") if l.strip()]
        body = max(
            (l for l in lines if not l.startswith(("Library ID", "Started running", "Platforms", "Active", "See ad"))),
            key=len,
            default="",
        )

        ads.append({
            "competitor": competitor["name"],
            "library_id": lib.group(1),
            "started": started.group(1),
            "days_running": days_running(started.group(1)),
            "ad_text": body,
            "landing_page": landing,
            "ad_url": f"https://www.facebook.com/ads/library/?id={lib.group(1)}",
            "card_text": text,  # kept so the AI step can read everything later
        })
    return ads


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", help="scrape just one competitor by name")
    parser.add_argument("--show", action="store_true", help="show the browser window")
    args = parser.parse_args()

    DATA_DIR.mkdir(exist_ok=True)
    all_ads = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not args.show)
        page = browser.new_page(locale="en-US")

        for comp in load_competitors(only=args.only):
            print(f"\n→ {comp['name']}: searching '{comp['search_term']}'")
            page.goto(LIBRARY_URL.format(query=quote(comp["search_term"])), wait_until="domcontentloaded")
            time.sleep(4)
            scroll_to_load(page)
            ads = extract_ads(page, comp)
            print(f"  found {len(ads)} active ads")
            all_ads.extend(ads)
            time.sleep(3)  # be polite: don't hammer the site

        browser.close()

    # Longest-running first = most likely to be profitable.
    all_ads.sort(key=lambda a: a["days_running"], reverse=True)

    (DATA_DIR / "ads.json").write_text(json.dumps(all_ads, indent=2))
    fields = ["competitor", "days_running", "started", "ad_text", "landing_page", "ad_url", "library_id"]
    with open(DATA_DIR / "ads.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(all_ads)

    print(f"\nSaved {len(all_ads)} ads to data/ads.csv")
    print("Top 5 longest-running:")
    for a in all_ads[:5]:
        print(f"  {a['days_running']:>4} days  {a['competitor']}: {a['ad_text'][:70]}")


if __name__ == "__main__":
    main()
