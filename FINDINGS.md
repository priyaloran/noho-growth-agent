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

## Dec 20, 2026: Claude analysis (analyze.py, $0.13)

130 of 140 ads tagged (one batch of 10 was lost). Full report is in data/insights.md.

- **Most competitor ads are risky.** 75 of 130 were tagged high compliance risk
  and only 10 low. The category's top angle (transformation/results) is the
  one NOHO can't copy.
- **The volume winners are transformation/results and price/value** (most ads
  and versions). **The per-ad longevity winner is social proof/reviews**
  (avg 78 days; the Healthline review ran 221 days). The score rewards volume,
  so read both.
- **Labs-first is whitespace.** Only 1 competitor ad (Hims at-home T test, 88
  days, 6 versions) uses a labs angle. That is NOHO's strongest wedge.
- **Generic clinician messaging doesn't last** (avg 25 days, none at 60+). Use
  *named* clinicians as the proof layer, not as the headline.
- **Zero recovery ads** in the dataset, so recovery angles are hypotheses to
  test organically first.
- **Proposed top 5 NOHO angles:** Labs first, not guesswork · Meet your
  clinician · What members say about the care · Peptides, explained honestly ·
  Here's exactly how it works (and what it includes).

## Dec 20, 2026: Ad copy loop (generate_copy.py)

- 18 concepts written → all 18 passed compliance once the keyword filter stopped
  flagging compliant "not FDA-approved" disclaimers (two fixes). Run cost: $2.42 for the first, failed version and
  $0.12 for the re-review.
- **Lesson for the Loom:** the first version of the filter blocked every ad,
  because a naive keyword check can't tell "FDA-approved" from "not FDA-approved."
  Calibrating the reviewer (clear violation = revise; softer concern = pass plus
  a human flag) is what made the loop usable. This is where the human touchpoints live.
- **Recurring human-review flags:** LegitScript status before any Meta Rx ad;
  verify the Trustpilot rating and date; consent for named clinicians and
  reviews; paid-partnership disclosure on creator content; legal sign-off that
  "protocol built around your biology" isn't read as a personalized-formulation
  claim; whether Access members also get a named clinician; whether the $149
  panel price can be advertised.

## Dec 27, 2026: NOHO site re-check, teardown and creator scan

- **NOHO's site changed after our scrape.** It now shows a LegitScript seal, public
  prices (semaglutide from $165, tirzepatide from $200, Elite $149/mo), a "no
  membership needed" Access path, and no labs panel or quiz. NOHO also announced a
  $20M seed (8VC, Diffusion) on Dec 15. The playbook's "is NOHO LegitScript-certified?"
  question is answered: yes, so paid Meta is open.
- **Teardown** (deliverables/noho_landing_teardown.md): strong on price transparency and
  compliance; proof is hidden (Trustpilot 4.5/30 reviews not shown, one named clinician,
  no press or investors). Top fixes: proof above the fold, a 60-second routing quiz,
  labs as the Elite hook.
- **Creator scan** (deliverables/noho_creator_scan.md, desk research): peptide content
  is huge (230M TikTok views, 130K IG posts by May 2026) but dominated by gray-market
  affiliates. TikTok bans Rx ads and blocks BPC-157 searches. NOHO's lane: clinician-led
  education, micro HCP creators, athlete investors, care-focused member stories, no
  discount-code affiliates.
- **Demo page** (demo/index.html + demo/data.json): clickable version of the
  agent's results with a live "write and check an ad" loop. 12 of the 18 concepts
  mention the retired $149 panel, so re-run generate_copy.py with the updated
  noho_context.md to refresh them.
