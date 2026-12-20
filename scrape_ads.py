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
    "&q=%22{query}%22&search_type=keyword_exact_phrase&media_type=all"
)

DATA_DIR = Path("data")
STARTED_RE = re.compile(r"Started running on ([A-Z][a-z]{2} \d{1,2}, \d{4})")
LIBRARY_ID_RE = re.compile(r"Library ID:\s*(\d+)")
AGE_GATE = "confirm your age"
PAGE_ID_RE = re.compile(r"facebook\.com/(?:profile\.php\?id=(\d+)|(\d{6,}))")
PAGE_URL = (
    "https://www.facebook.com/ads/library/"
    "?active_status=active&ad_type=all&country=US"
    "&view_all_page_id={page_id}&search_type=page&media_type=all"
)
SKIP_PREFIXES = ("Library ID", "Started running", "Platforms", "Active", "See ad", "See summary",
                 "This ad has multiple versions", "Sponsored", "To see this content")


def is_competitors_ad(ad, competitor):
    """Keyword search also returns ads that just MENTION the brand.
    Keep only ads whose advertiser page matches the brand."""
    match = competitor.get("advertiser_match") or competitor["name"]
    adv = ad["advertiser"].strip().lower()
    for m in (m.strip().lower() for m in match.split("|") if m.strip()):
        # short names like "Ro" must match exactly, or "Rose Clinic" would count
        if (adv == m) if len(m) <= 3 else (m in adv):
            return True
    return False


def collapse_variants(ads):
    """Brands run the same ad many times with small tweaks (different images,
    audiences). Group identical copy into one row and count the versions:
    lots of versions = the brand is actively testing and scaling that idea."""
    groups = {}
    for ad in ads:
        key = (ad["advertiser"].lower(), ad["ad_text"][:200].lower())
        if ad["age_gated"]:
            key = (ad["advertiser"].lower(), ad["library_id"])  # copy is hidden, can't group
        g = groups.get(key)
        if g is None:
            groups[key] = {**ad, "versions": 1}
        else:
            g["versions"] += 1
            if ad["days_running"] > g["days_running"]:
                groups[key] = {**ad, "versions": g["versions"]}
    return list(groups.values())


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
              // Climb to the BIGGEST box that still holds only this one ad.
              // (Stopping early only grabbed the card's header, which has no
              // advertiser name or ad copy.)
              const count = el => (el.innerText.match(/Library ID:/g) || []).length;
              let box = label;
              while (box.parentElement && box.parentElement !== document.body
                     && count(box.parentElement) <= 1) {
                box = box.parentElement;
              }
              if (!box.innerText.includes('Started running on')) continue;
              cards.push({
                text: box.innerText,
                links: [...box.querySelectorAll('a')].map(a => ({href: a.href, text: a.innerText.trim()})),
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

        links = [real_url(l["href"] or "") for l in card["links"]]
        landing = next((l for l in links if l.startswith("http") and "facebook.com" not in l), "")

        lines = [l.strip() for l in text.split("\n") if l.strip()]

        # On every card the advertiser's page name sits right above "Sponsored".
        advertiser = ""
        if "Sponsored" in lines:
            i = lines.index("Sponsored")
            advertiser = lines[i - 1] if i > 0 else ""

        age_gated = AGE_GATE in text

        # The advertiser's name links to their Facebook page; its number is the page ID.
        page_id = ""
        for l in card["links"]:
            if advertiser and l["text"] == advertiser:
                m = PAGE_ID_RE.search(l["href"] or "")
                if m:
                    page_id = m.group(1) or m.group(2)
                    break

        # Ad copy = the longest block of text in the card that isn't metadata.
        body = max(
            (l for l in lines if not l.startswith(SKIP_PREFIXES) and l != advertiser),
            key=len,
            default="",
        )

        ads.append({
            "competitor": competitor["name"],
            "advertiser": advertiser,
            "page_id": page_id,
            "age_gated": age_gated,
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
    parser.add_argument("--debug", action="store_true",
                        help="print which advertisers show up and save every raw ad")
    parser.add_argument("--login", action="store_true",
                        help="use a saved Facebook login so age-restricted ads are visible")
    args = parser.parse_args()

    DATA_DIR.mkdir(exist_ok=True)
    all_ads, all_raw = [], []

    with sync_playwright() as p:
        if args.login:
            # A saved browser profile on your laptop (git ignores it) that keeps
            # you signed in between runs. Sign in once; later runs reuse it.
            browser = p.chromium.launch_persistent_context(
                "browser-profile", headless=False, locale="en-US")
            page = browser.pages[0] if browser.pages else browser.new_page()
            page.goto("https://www.facebook.com/")
            input("\nIf you're not signed in, sign in to Facebook in the browser window,"
                  "\nthen come back here and press Enter... ")
        else:
            browser = p.chromium.launch(headless=not args.show)
            page = browser.new_page(locale="en-US")

        for comp in load_competitors(only=args.only):
            print(f"\n→ {comp['name']}: searching '{comp['search_term']}'")
            page.goto(LIBRARY_URL.format(query=quote(comp["search_term"])), wait_until="domcontentloaded")
            time.sleep(4)
            scroll_to_load(page)
            raw = extract_ads(page, comp)

            # Pass 2: keyword search only finds ads whose TEXT names the brand.
            # Their page's full ad list has every ad they run, so go there.
            page_ids = {a["page_id"] for a in raw if a["page_id"] and is_competitors_ad(a, comp)}
            # Page IDs you looked up by hand (competitors.csv) always get scraped too,
            # for pages whose link uses a name instead of a number.
            page_ids |= {x.strip() for x in (comp.get("page_ids") or "").split("|") if x.strip()}
            page_ids = sorted(page_ids)
            if page_ids:
                print(f"  found their page(s): {', '.join(page_ids)} → loading every ad they run")
                for pid in page_ids:
                    time.sleep(3)
                    page.goto(PAGE_URL.format(page_id=pid), wait_until="domcontentloaded")
                    time.sleep(4)
                    scroll_to_load(page, max_scrolls=30)
                    raw += extract_ads(page, comp)
                # the same ad can appear in both passes
                raw = list({a["library_id"]: a for a in raw}.values())
            all_raw.extend(raw)
            if args.debug:
                from collections import Counter
                counts = Counter(a["advertiser"] or "(no name found)" for a in raw)
                print("  advertisers in results:", counts.most_common(10))
            theirs = [a for a in raw if is_competitors_ad(a, comp)]
            ads = collapse_variants(theirs)
            gated = sum(a["age_gated"] for a in ads)
            print(f"  {len(raw)} ads mention them, {len(theirs)} are theirs, "
                  f"{len(ads)} unique ads ({gated} hidden behind age check)")
            all_ads.extend(ads)
            time.sleep(3)  # be polite: don't hammer the site

        browser.close()

    # Longest-running first = most likely to be profitable.
    all_ads.sort(key=lambda a: a["days_running"], reverse=True)

    (DATA_DIR / "ads.json").write_text(json.dumps(all_ads, indent=2))
    (DATA_DIR / "raw_ads.json").write_text(json.dumps(all_raw, indent=2))
    fields = ["competitor", "advertiser", "days_running", "versions", "started", "age_gated",
              "ad_text", "landing_page", "ad_url", "library_id"]
    with open(DATA_DIR / "ads.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(all_ads)

    print(f"\nSaved {len(all_ads)} ads to data/ads.csv")
    print("Top 5 longest-running:")
    for a in all_ads[:5]:
        copy = "[hidden: age check]" if a["age_gated"] else a["ad_text"][:60]
        print(f"  {a['days_running']:>4} days  x{a['versions']:<3} {a['advertiser']}: {copy}")


if __name__ == "__main__":
    main()
