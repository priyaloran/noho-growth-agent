# Findings log

Running notes on what the growth agent turns up, for the final playbook and Loom.

## Dec 20, 2026: Meta ad scrape, first pass

**What we saw:** Direct peptide competitors returned zero active Meta ads
(Meto Health, Nava Center, PepScribe), and Pep Club had none of its own (3 ads
from other advertisers mentioned it). Big telehealth brands do run ads (e.g.
Henry Meds: ~4–5 active ads, the longest at 37 days).

*To verify:* confirm in the Ad Library advertiser dropdown that these brands
truly have no pages running ads (zeros could also mean the brand page wasn't found).

**What it means:**

1. **Paid Meta is a big-company game in this category.** Meta only allows
   prescription-drug ads from LegitScript-certified advertisers. Hims, Noom, Ro
   and Henry Meds can afford certification and big budgets, so their ads show
   what works at scale.
2. **NOHO's direct rivals are competing somewhere else**, most likely search,
   creators and organic social. That makes the social hooks step (creators,
   TikTok, Instagram) more important than planned.
3. **If NOHO has or gets LegitScript certification**, paid Meta is a lane its
   direct rivals mostly can't enter. That could be a strong GTM recommendation.
   *Open question:* is NOHO certified? (Check legitscript.com, or whether
   NOHO's own Ad Library search returns ads.)

**Known gap:** keyword search only finds ads whose text names the brand, and
some brand pages can't be found automatically, so a few brands may be slightly
undercounted. Chose to proceed with the automatic results.

## Dec 20, 2026: Full scrape (13 brands) + landing pages

**Coverage:** 142 unique ads (Hims & Hers 52, TrimRx 39, Noom 37, Ro 7,
Henry Meds 4, The Protocole 1), 57 landing pages. Zero ads from Meto, Nava,
PepScribe, Pep Club, TelePeptide, Feel Peptides.

**NOHO itself: no Meta ads found.** The 2 "NOHO" hits were a different company
(noholabs.ai, B2B ops agents). So NOHO (noholabs.com) is likely not running
Meta ads today. This is an opportunity, and it ties back to the LegitScript question.

**Patterns in what's working:**

1. **Eligibility quiz funnels are the standard.** Almost every GLP-1 landing
   page is a quiz ("See if you qualify", "Am I eligible?", "Start FREE
   Evaluation"). NOHO's quiz intake matches the category norm.
2. **Price anchoring up front.** TrimRx $89/mo, Henry Meds "from $97/month",
   Noom $29/mo and "Medicare GLP-1s for $50/mo". NOHO publishes no prices
   publicly, which is a contrast worth deciding on deliberately.
3. **Borrowed trust wins the longest runs.** Noom's longest ad (221 days) is a
   Healthline "honest review" advertorial. Ro uses celebrities (Charles Barkley,
   Mindy Kaling). TrimRx runs "no shame" messaging (12 versions, 88 days) and an
   anti-hidden-fees angle (97 days).
4. **Creator ads are real paid inventory.** TrimRx and Hims run partnership ads
   through creators' Instagram accounts (e.g. UGC/"mama" creators). Creators work
   in paid as well as organic.
5. **Big platforms are entering NOHO's categories.** Noom is already running a
   peptide ad: "Oxytocin Peptide for Calm," $99, quiz-gated. That's a direct
   overlap with NOHO's mood category.

**Data gaps:** Hims landing pages loaded as blank/bot-check pages (headline =
"www.hims.com"), so Hims page breakdowns are missing. Some ad_text fields
captured the legal disclaimer instead of the hook; the Claude analysis step
should read the full card text.
