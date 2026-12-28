# NOHO Growth Agent

A growth agent that scouts NOHO's competitors the way athletes watch film:
find the rivals, pull their longest-running Meta ads, follow them to the
landing page, and turn what's working into a go-to-market playbook for NOHO.

## The agent flow

1. **Competitor discovery** → `competitors.csv`
2. **Ad intelligence** → `scrape_ads.py` pulls active ads from the Meta Ad Library, ranked by days running *(built)*
3. **Social hooks** → creator and organic scan, desk research in `deliverables/noho_creator_scan.md` *(scanner is next)*
4. **Landing pages** → `landing_pages.py` breaks down headline, proof, offer, quiz, pricing, CTA *(built)*
5. **Mapping + creative** → `analyze.py` scores angles and maps them to NOHO; `generate_copy.py` runs the copy loop (generate → compliance → revise → score) *(built)*

6. **Demo** → `demo/index.html`, a clickable view of the results with a live write-and-check loop. Refresh its data with `python build_demo_data.py`.

Other deliverables: `deliverables/noho_landing_teardown.md` (NOHO's own homepage vs. the winning patterns).

Human checkpoints: medical-claims/compliance review, brand voice, and budget calls.

## Setup (one time)

```bash
git clone https://github.com/priyaloran/noho-growth-agent.git
cd noho-growth-agent
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
playwright install chromium
cp .env.example .env               # then paste your Claude API key into .env
```

## Run the ad scraper

```bash
python scrape_ads.py --only "Ro" --show   # test on one brand and watch the browser
python scrape_ads.py                      # all competitors
```

Results land in `data/ads.csv`, longest-running ads first.

## Adding a brand's page IDs (recommended)

Some brands run ads from more than one Facebook page, and some pages can't be
found automatically. To add one by hand:

1. Go to facebook.com/ads/library, choose "All ads" and "United States".
2. Type the brand and pick it from the dropdown under **Advertisers**.
3. Copy the number after `view_all_page_id=` in the address bar.
4. Paste it in that brand's `page_ids` column in `competitors.csv`
   (separate several with `|`).

## Notes

- Ad Library keyword search matches ad text, so some results may be from other advertisers. The analysis step filters these.
- Meta's terms restrict automated collection. This is a small, polite research run for a take-home; a production version would use a licensed ad-intelligence tool or Meta's permission.
