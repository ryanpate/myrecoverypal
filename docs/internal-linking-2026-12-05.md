# Internal linking: MyRecoveryPal (2026-12-05)

Sources: Search Console (domain property, Sep 4 - Dec 3, 2026: 99.2K impressions, 1.49K clicks), the Page indexing report, a live crawl of 1,203 pages (everything except individual meeting listings, which were spot-checked), and the templates on `origin/main` (1f36a0a2).

Search Console hides most individual searches, so the demand test uses page-level impressions and the headroom test uses the named searches. Link counts are body links only (menu and footer left out). **Benchmark:** the pages ranking top 3 (medallion maker, the tool pages) have about 112 body links each, almost all from a tools block repeated on blog and resource pages.

## Verdict

One content page passes all three tests: `/online-meetings-proof-of-attendance/` (173 impressions, position 4.7-6.8 on its searches, 4 body links). Beyond that, the useful changes are template-level:
- the city meeting pages are three clicks deep with no links between them;
- weak link text sits on about 22,000 meeting pages;
- three pages are orphans.

Most other high-impression pages already have plenty of links. Their problem is the page itself.

## 1. Link recommendations

Template edits, so each covers many pages. Rows 1-3 change only link text or add a link to words that already appear; rows 4-5 add a short line and need your OK on wording.

| # | Approve? | Where | Current text | Change | Target | Search it came from |
|---|---|---|---|---|---|---|
| 1 | not yet | `_court_meeting_cta.html`, logged-out branch (every meeting page, ~21,800) | link text "Free printable sheet" | link text becomes "Free AA attendance sheet for court" | `/court-ordered-meeting-attendance-sheet/` | "aa attendance sheet for court pdf" (24, pos 8.5), "aa attendance sheet for court" (7, pos 9.3) |
| 2 | not yet | same block | link text "How it works" | link text becomes "court-ordered meeting tracker" | `/court-ordered-meeting-tracker/` | page's own topic; its named searches are too small to pick from [CONFIRM] |
| 3 | not yet | `_court_compliance_nudge.html` (finder and city pages) | button "Learn more" | button text becomes "How court meeting tracking works" | `/court-ordered-meeting-tracker/` | same as row 2 |
| 4 | not yet | `_court_meeting_cta.html`, online meetings only (586 pages, `online-*` slugs) | (none) | add "· Proof of attendance for online meetings" after the sheet link | `/online-meetings-proof-of-attendance/` | "online aa meetings proof of attendance" (5, pos 6.8), "do online aa meetings count for court" (3, pos 4.7) |
| 5 | not yet | city meeting page template | (none) | add a "Nearby cities" row: 4-6 links to sibling cities in the same state, link text "AA meetings in <City>" | the sibling city pages | "aa meetings chula vista" (81, pos 10.9), "aa meetings in chula vista" (23, pos 9.9), "aa meetings garden grove" (27, pos 12.1) |

Why row 5: about 45 city pages have 100+ impressions at positions 8-17 (Chula Vista 588, Costa Mesa 540, Lakewood 451, Phoenix 363...). Each is reached only as Meetings hub → state page → city page (three clicks), and each gets exactly one body link (from its state page). The skill's two-click rule and the link-deficit test both point here.

## 2. No-action list

| Page | Impressions | Position | Failed test / reason |
|---|---|---|---|
| `/sobriety-calculator/` | 18,292 | 8.7 page / 29-42 on "sobriety calculator", "sober date calculator" | Headroom: head searches sit at 29-42, too far for links to move. CTR is 0.4%. Hand to `optimize-existing-page`. It may also be competing with the clean-time calculator for "days clean counter". |
| `/clean-time-calculator/` | 7,358 | ~8 ("clean date calculator" 190, "clean time calculator" 168) | Link deficit: already 114 body links, at the benchmark. The problem is the page or its title; hand to `optimize-existing-page`. Best upside on the site. |
| `/sober-grid-alternative/` | 915 | 10.1 on "sober grid" | Link deficit: 113 body links. Page-level work. |
| `/sobriety-medallion-maker/` | 1,684 | 1-2 on "sobriety badge" | Already top 3. |
| `/court-ordered-meeting-tracker/` | 450 | 5.9 | Link deficit: linked from every meeting page. |
| `/court-ordered-meeting-attendance-sheet/` | 137 | 5-9 | Link deficit: linked from every meeting page (only the link text is weak; row 1). |
| `/ai-recovery-coach/`, `/alcohol-recovery-app/`, `/drug-addiction-recovery-app/`, `/store/`, `/` | 250-1,080 | 22-48 | Headroom: beyond position 15. Content and competition, not links. |
| `/online-aa-meetings/` | - | - | "Crawled - currently not indexed" despite 114 body links. Links aren't the problem; it likely overlaps `/support/meetings/`. Page-level fix or merge. |

**Wrong move to avoid:** treating the sobriety calculator's 18K impressions and 0.4% CTR as a linking problem. It's a title and position problem.

## 3. Page-creation list

- **"aa intergroup" (58, pos 5.4)** lands on CA meeting pages. Consider a page on what an intergroup is and how to reach yours [CONFIRM it fits the site].
- **"aa meetings orange county" (27, pos 45.7), "aa meetings in orange county calif" (23, pos 51).** There are city pages but no county or region page. A county hub (Orange County first) would also give the city pages a second parent.
- **"aa classes online court approved" (10, pos 43.5).** A different intent from proof of attendance (court-approved *classes*). Only if the product covers it [CONFIRM].

## 4. Structural fixes

- **Orphans:**
  - `/drug-addiction-recovery-app/` is in the sitemap (666 impressions) with no body links.
  - ~~`/opioid-recovery-app/` has no links~~ Correction (same day): it's an intentional 301 to the drug-addiction page, so it isn't an orphan. Search Console was showing an old URL.
  - Link both from the homepage or the other recovery-app pages, or noindex them if they're retired.
- **Resource guides sit 4 body clicks deep, and most are "Crawled - currently not indexed".** That covers coping-skills, find-a-sponsor, relapse-prevention-plan, mindfulness, sleep-nutrition, trigger worksheet, support-without-enabling, and the 10 audio reflections. Link each guide from `/resources/` directly, and from the tool page it pairs with (e.g. the relapse-prevention guide from `/relapse-prevention-plan/`).
- **Meetings hub links no city pages.** `/support/meetings/` links the 32 state pages only. Add a "Popular cities" block with the top 10-15 cities by impressions to cut them to two clicks.
- **Court nudge on finder and city pages starts `display:none`** and is shown by JavaScript. The link is in the HTML, but Google may give hidden-on-load content less weight. Rows 1-2 on the always-visible meeting-page block matter more.
- **robots.txt (Cloudflare managed):** OAI-SearchBot and Claude-SearchBot are allowed, so ChatGPT and Claude search answers can include the site. Claude-User and ChatGPT-User are blocked, so when a person asks ChatGPT or Claude to open a myrecoverypal.com link, it can't. That's a Cloudflare AI Crawl Control setting; leave it or allow those two [your call].
- Checked and fine: no nofollow internal links, no dead internal links (the one 404 is Cloudflare's email-protection URL), and the meeting pages' court block is plain `<a href>`.

## Not checked

- The "Discovered - currently not indexed" list (5,719 URLs). Search Console wouldn't open it here, so I didn't confirm whether it holds content pages or only meeting listings.
- Inlink counts from individual meeting pages beyond the template block (spot-checked 3 pages).
- Backlinks.
