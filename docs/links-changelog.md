# Internal links change log

Every internal-link change made from an internal-linking pass, with how to undo it. Newest first.

## 2026-12-05 (part 28): commit 74b661e0 (branch `claude/meetings-hub-fix2`)

Meetings hub, second pass after part 13: "Popular cities" also links the city pages with the most search impressions. Ryan asked for the page to be fixed. **Live 2026-12-05** (merged in #301, f56bfb38; the live hub shows 20 city links, all eight searched-for cities included, every link loads).

| # | Where | Before | After | Target | Undo |
|---|---|---|---|---|---|
| 1 | `meeting_list.html` "Popular cities" (list built by `popular_cities()` in `support_services/views.py`) | the 12 hub cities with the most meetings | those 12, plus up to 8 searched-for cities: Chula Vista, Costa Mesa, Lakewood CO, Centennial, St. Louis, Laredo, Bloomington MN, Kerrville; link text "AA meetings in <City>, <ST>" | each city hub page | empty `SEARCHED_CITIES`, or revert 74b661e0 |

Search Console, Sep 4 - Dec 3 2026 (impressions, average position): Chula Vista 588 / 11.1, Costa Mesa 540 / 18.0, Lakewood 451 / 16.9, Centennial 242 / 16.6, St. Louis 227 / 9.8, Laredo 215 / 10.4, Bloomington 209 / 14.8, Kerrville 197 / 9.6. Phoenix (363 / 9.6) was already in the top 12. Queens (214 / 22.7) was left out: too far down for links to help.

Check in about 6 weeks: the same eight pages.

## 2026-12-05 (part 27): commit 190421be (branch `claude/probation-proof-fix2`)

Prove-meeting-attendance-to-probation-officer page, second pass after part 12: the competitor table was re-checked against each source and its "checked" note re-dated; our own cell states the confirmation window. Ryan asked for the page to be fixed. **Live 2026-12-05** (merged in #300, 9bbd454b; checked on the live site). No link changes. Undo: `git revert 190421be`.

Sources checked 2026-12-05: copecompass.com/court-verification/ and /pricing/ and its Google Play listing; App Store listings for My Meeting Card (id6472879940) and MeetingMaker (id1569057287); 12 Step Online from web.archive.org (12step-online.com returned 504 that day). Re-check when the page is next touched: prices change.

## 2026-12-05 (part 26): commit 5bb9b0ce (branch `claude/online-proof-fix2`)

Online meetings proof of attendance page, second pass after part 11: FAQ on court-approved classes added, "not every group confirms" stated, the "Best" tag on our own method replaced. Ryan asked for the page to be fixed. **Live 2026-12-05** (merged in #299, 5056fe62; checked on the live site). No link changes. Title and H1 unchanged. Undo: `git revert 5bb9b0ce`.

## 2026-12-05 (part 25): commit 3c9b4e17 (branch `claude/attendance-sheet-fix2`)

AA attendance sheet for court page, second pass after part 10: court card FAQ added, "groups may decline to sign" and the confirmation window stated, two overclaims softened. Ryan asked for the page to be fixed. **Live 2026-12-05** (merged in #298, bc78fca1; checked on the live site). No link changes. Title and H1 unchanged. Undo: `git revert 3c9b4e17`.

## 2026-12-05 (part 24): commit 701aea07 (branch `claude/court-tracker-fix2`)

Court-ordered meeting tracker page, second pass after part 9: confirmation window and online chat link stated, privacy answer corrected, FAQ markup built from the visible FAQ. Ryan asked for the page to be fixed. **Live 2026-12-05** (merged in #297, 26e1fbae; checked on the live site). No link changes. Title and H1 unchanged. Undo: `git revert 701aea07`.

## 2026-12-05 (part 23): commit 0943b34b (branch `claude/ai-coach-fix2`)

AI recovery coach page, second pass after part 7. The page copy was re-checked and holds; the one false statement was "the count resets at midnight", because the limit reset at midnight UTC. The code now resets at the member's own midnight, and the page says "in your time zone". Ryan asked for the page to be fixed. **Live 2026-12-05** (merged in #296, b4dbd954, with a second commit adding a two-days-per-24-hours backstop; live page checked, limit itself not tested live). No link changes. This is a behaviour change in `apps/accounts/coach_service.py`. Undo: `git revert 0943b34b`.

## 2026-12-05 (part 22): commit 93b73e3d (branch `claude/relapse-plan-fix2`)

Relapse prevention plan, second pass after part 8. The landing page's own copy was re-checked and left alone. The fix is the resource guide at `/resources/resource/relapse-prevention-plan/`, which had the same title ("Relapse Prevention Plan Template") and competed with the landing page; it is retitled "How to Write a Relapse Prevention Plan". Ryan asked for the page to be fixed. **Live 2026-12-05** (merged in #295, 11588631; the live guide shows "How to Write a Relapse Prevention Plan" and the landing page links it).

| # | Where | Before | After | Target | Undo |
|---|---|---|---|---|---|
| 1 | `relapse_prevention_plan.html`, template section intro | (no link) | "how to write a relapse prevention plan" | `/resources/resource/relapse-prevention-plan/` | revert 93b73e3d |

The guide's title lives in `populate_resource_content.py` and is applied by `start.sh` on deploy; reverting the commit and redeploying restores the old title.

Check in about 6 weeks: "relapse prevention plan template" on the landing page (20 impressions, pos 65.6 on Dec 5), and whether the guide gets indexed under its new title.

## 2026-12-05 (part 21): commit 1b112fb7 (branch `claude/clean-time-fix2`)

Clean time calculator, third pass after parts 4 and 20: key tag names made consistent, an app FAQ added, FAQ markup built from the visible FAQ. Ryan asked for the page to be fixed. **Live 2026-12-05** (merged in #294, 54072b08; checked on the live site). Title and H1 unchanged.

| # | Where | Before | After | Target | Undo |
|---|---|---|---|---|---|
| 1 | `clean_time_calculator.html`, key tag section | "given out at meetings" (no link) | "find an NA meeting" | `/support/meetings/na/` | revert 1b112fb7 |
| 2 | same, new FAQ answer | (none) | "Get the iPhone app" | `/get-app/` | as above |

## 2026-12-05 (part 20): commit 8ba003bc (branch `claude/sobriety-calc-fix2`)

Sobriety calculator, second pass after part 3, and the same fix on the clean-time calculator: the "benefits unlocked" timeline no longer makes medical claims, and the privacy wording allows for the milestone-email form. Ryan asked for the sobriety calculator to be fixed. **Live 2026-12-05** (merged in #293, d2dbd78b; checked on the live site and in a browser). No link changes. Titles and H1s unchanged. Undo: `git revert 8ba003bc` (before merge), or revert the merge commit after.

## 2026-12-05 (part 19): commit babcb3b2 (branch `claude/medallion-maker-fix`)

Sobriety medallion maker page: accuracy pass (3 styles need no signup, not 24), title gains "Virtual", FAQ markup built from the visible FAQ. Also fixes a raw `&rsquo;` shown in one meetings-hub FAQ question since part 13. Ryan asked for the page to be fixed. **Live 2026-12-05** (merged in #292, 9a8e6654; checked on the live site, including the meetings hub question). No link changes. Undo: `git revert babcb3b2` (before merge), or revert the merge commit after.

Check in about 6 weeks: "virtual sobriety chip" (21 impressions, pos 19.9 on Dec 5), "sobriety badge" (33, pos 1.8, 0 clicks), page overall (1,684 impressions, 147 clicks, pos 5.2).

## 2026-12-05 (part 18): commit 07411c37 (branch `claude/drug-app-fix`)

Drug addiction recovery app page, second pass after part 6: unsourced withdrawal timelines replaced with "get medical advice" and SAMHSA links, claims corrected, FAQ markup built from the visible FAQ. Ryan asked for the page to be fixed. **Live 2026-12-05** (merged in #291, 930ac2c6; checked on the live site).

| # | Where | Before | After | Target | Undo |
|---|---|---|---|---|---|
| 1 | `drug_addiction_recovery_app.html`, hero | (no link) | "Get the iPhone app" | `/get-app/` | revert 07411c37 |
| 2 | same, hero | (no link) | "Try the clean time calculator, no signup" | `/clean-time-calculator/` | as above |
| 3 | same, features list | (no link) | "Anchor, the AI recovery coach" | `/ai-recovery-coach/` | as above |
| 4 | same, features list | "Crisis Resources" (no link) | "Breathing and grounding tools" | `/craving-sos/` | as above |
| 5 | same, pricing paragraph | (no link) | "Compare the plans" | `/accounts/pricing/` | as above |
| 6 | same, NA FAQ answer | (no link) | "find NA meetings", "clean time calculator" | `/support/meetings/na/`, `/clean-time-calculator/` | as above |
| 7 | same, withdrawal section (external) | (no link) | "SAMHSA's National Helpline", "FindTreatment.gov" | samhsa.gov, findtreatment.gov | as above |

Check in about 6 weeks: "addiction recovery app" (100 impressions, pos 93.5 on Dec 5), "addiction tracker" (15, pos 48.1), page overall (666 impressions, pos 47.6).

## 2026-12-05 (part 17): commit 0e275556 (branch `claude/alcohol-app-fix`)

Alcohol recovery app page, second pass after part 6: retitled to "sobriety calculator app", claims corrected, FAQ markup built from the visible FAQ. Ryan asked for the page to be fixed. **Live 2026-12-05** (merged in #290, 9fa1dbc8; checked on the live site).

| # | Where | Before | After | Target | Undo |
|---|---|---|---|---|---|
| 1 | `alcohol_recovery_app.html`, hero | (no link) | "Get the iPhone app" | `/get-app/` | revert 0e275556 |
| 2 | same, hero | (no link) | "Try the sobriety calculator, no signup" | `/sobriety-calculator/` | as above |
| 3 | same, cravings paragraph | (no link) | "Craving SOS" | `/craving-sos/` | as above |
| 4 | same, features list | (no link) | "Anchor, the AI recovery coach" | `/ai-recovery-coach/` | as above |
| 5 | same, pricing paragraph | (no link) | "Compare the plans" | `/accounts/pricing/` | as above |
| 6 | same, first FAQ answer | (no link) | "sobriety calculator" | `/sobriety-calculator/` | as above |

Check in about 6 weeks: "sobriety calculator app" (51 impressions, pos 30.5 on Dec 5), "aa sobriety calculator app" (23, pos 30.3), and that `/sobriety-calculator/` did not lose ground on "sobriety calculator" (this page now uses the phrase with "app").

## 2026-12-05 (part 16): commit 314884f8 (branch `claude/homepage-fix`)

Homepage: visible FAQ (markup built from it), H1 and title now say "sobriety tracker", links to the top tools added, descriptions rewritten; site-wide default descriptions in `base.html` no longer mention sponsors, support groups or 24/7. Ryan approved items 1-5 of the homepage audit. **Live 2026-12-05** (merged in #289, 534983be; checked on the live site: 6 tool links all 200, 6 FAQ questions visible and in the markup).

| # | Where | Before | After | Target | Undo |
|---|---|---|---|---|---|
| 1 | `index.html`, new "Free tools and guides" section | (no link) | "Sobriety calculator" | `/sobriety-calculator/` | delete the `#ml-tools` section |
| 2 | same | (no link) | "Clean time calculator" | `/clean-time-calculator/` | as above |
| 3 | same | (no link) | "Relapse prevention plan template" | `/relapse-prevention-plan/` | as above |
| 4 | same | (no link) | "Alcohol recovery app" | `/alcohol-recovery-app/` | as above |
| 5 | same | (no link) | "Drug addiction recovery app" | `/drug-addiction-recovery-app/` | as above |
| 6 | same | (no link) | "Sober Grid alternative" | `/sober-grid-alternative/` | as above |
| 7 | `index.html`, new FAQ answers | (none) | "privacy policy", "More about Anchor" | `/privacy/`, `/ai-recovery-coach/` | delete the `#ml-faq` section |

Undo everything: `git revert 314884f8` (before merge), or revert the merge commit after.

Check in about 6 weeks: "sobriety tracker" on the homepage (109 impressions, pos 25.6, 0 clicks on Dec 5) and the homepage overall (747 impressions, pos 28.9).

## 2026-12-05 (part 15): commit 9536150b (branch `claude/no-android-claims`)

App markup on 12 page templates no longer lists Android as an operating system (no Android app is published; Ryan confirmed 2026-12-05). **Live 2026-12-05** (merged in #288, 915d2ad9; checked on six live pages). No link changes. When the Android app ships, add it back and delete `apps/core/test_no_android_claim.py`. Undo: `git revert 9536150b`.

## 2026-12-05 (part 14): commit 4f5c84fa (branch `claude/sober-grid-coach-fix`)

Sober Grid alternative page, follow-up to part 5: the AI coach was listed as Premium-only (free members get 3 messages a day). Ryan asked for the page to be fixed again. **Live 2026-12-05** (merged in #287, 98f249dd; checked on the live site).

| # | Where | Before | After | Target | Undo |
|---|---|---|---|---|---|
| 1 | `sober_grid_alternative.html`, feature table | "AI Recovery Coach" (no link) | "AI recovery coach" linked | `/ai-recovery-coach/` | revert 4f5c84fa |

## 2026-12-05 (part 13): commit 82943db2 (branch `claude/meetings-hub-fix`)

Meetings hub (`/support/meetings/`): city links added, state links renamed, H1 and title aligned, FAQ added (optimize-existing-page skill, plus the "Meetings hub links no city pages" structural fix from `docs/internal-linking-2026-12-05.md`). Ryan asked for the page to be fixed. **Live 2026-12-05** (merged in #286, c377a87c; checked on the live site: the 12 cities are Las Vegas, New York, Houston, Phoenix, San Diego, San Antonio, Tucson, Omaha, Seattle, Brooklyn, Columbus, Minneapolis, all 200).

| # | Where | Before | After | Target | Undo |
|---|---|---|---|---|---|
| 1 | `meeting_list.html`, new "Popular cities" section | (no city links) | 12 links, text "AA meetings in <City>, <ST>", the 12 hub cities with the most meetings (`hub_cities()[:12]`) | each city hub page | delete the `{% if popular_cities %}` block |
| 2 | same page, state list | inside a collapsed `<details>`, link text "CA (4984)" | always visible, link text "California (4,984)" | each state hub page | revert 82943db2 |
| 3 | same page, FAQ answers | (none) | "See online AA meetings happening today", "Browse NA meetings by state" | `/online-aa-meetings/`, `/support/meetings/na/` | delete the FAQ section |

Undo everything: `git revert 82943db2` (before merge), or revert the merge commit after.

Check in about 6 weeks: Search Console for the top city pages (Chula Vista, Costa Mesa, Lakewood, Phoenix) and for the hub itself (15 impressions, pos 16.5 on Dec 5).

## 2026-12-05 (part 12): commit 0408051c (branch `claude/probation-proof-fix`)

Prove-meeting-attendance-to-probation-officer page: accuracy fixes and FAQ markup sync (optimize-existing-page skill). Ryan asked for it. **Live 2026-12-05** (merged in #285, 9cf4f311; checked on the live site). One link added: the online-meetings FAQ answer links "How to get proof at online meetings" to `/online-meetings-proof-of-attendance/`. Every other link is unchanged. Undo: `git revert 0408051c` (before merge), or revert the merge commit after.

## 2026-12-05 (part 11): commit 56464e23 (branch `claude/online-proof-fix`)

Online meetings proof of attendance page: retitled to its searches, pricing section added, chair-link window stated, time zone and meeting count claims corrected, FAQ markup built from the visible FAQ (optimize-existing-page skill). Ryan asked for it. **Live 2026-12-05** (merged in #284, 6b1a73d5; checked on the live site). One link added: the new NA FAQ answer links "Find NA meetings" to `/support/meetings/na/`. Every other link is unchanged. Undo: `git revert 56464e23` (before merge), or revert the merge commit after.

Check in about 6 weeks: "online aa meetings proof of attendance" (5 impressions, pos 6.8 on Dec 5), "do online aa meetings count for court" (3, pos 4.7), "online na meetings with proof of attendance" (2, pos 25.5).

## 2026-12-05 (part 10): commit 55c3957d (branch `claude/attendance-sheet-fix`)

AA attendance sheet for court page: retitled to the search it gets, pricing section added, overclaims removed, FAQ markup built from the visible FAQ (optimize-existing-page skill). Ryan asked for it. **Live 2026-12-05** (merged in #283, d8c0523c; checked on the live site and the printable PDF). No link changes: the page keeps every link it had (the online-proof FAQ link now comes from the FAQ list in the view, same URL). Undo: `git revert 55c3957d` (before merge), or revert the merge commit after.

Check in about 6 weeks: "aa attendance sheet for court pdf" (24 impressions, pos 8.5, 0 clicks on Dec 5) and "aa attendance sheet for court" (7, pos 9.3).

## 2026-12-05 (part 9): commit 5d0b1f40 (branch `claude/court-tracker-fix`)

Court-ordered meeting tracker page: accuracy fixes and FAQ markup sync (optimize-existing-page skill). Ryan asked for it. **Live 2026-12-05** (merged in #282, 09573899; checked on the live site). No link changes: every link on the page is unchanged. Undo: `git revert 5d0b1f40` (before merge), or revert the merge commit after.

## 2026-12-05 (part 8): commit 59036af2 (branch `claude/relapse-plan-fix`)

Relapse prevention plan page rewrite (optimize-existing-page skill). Ryan asked for it. **Live 2026-12-05** (merged in #281, 6057954d; checked on the live site the same day). Link changes in it:

| # | Where | Before | After | Target | Undo |
|---|---|---|---|---|---|
| 1 | `relapse_prevention_plan.html`, "How to fill in your plan online", step 4 | (no link) | "Craving SOS" linked | `/craving-sos/` | revert 59036af2 |
| 2 | same page, hero and step CTAs (logged out) | "Start your plan free" → builder (login wall) | "Fill in your plan free" → sign-up; logged-in members get "Open my plan" → builder | `/accounts/register/`, builder | as above |
| 3 | same page, FAQ | trigger worksheet and coping skills links | kept, same anchors | unchanged | n/a |

Undo everything: `git revert 59036af2` (before merge), or revert the merge commit after.

Check in about 6 weeks: "relapse prevention plan template" (20 impr, pos 65.6 on Dec 5), "relapse prevention plan example" / "sample" / "form".

## 2026-12-05 (part 7): commit 0a33d4bd (branch `claude/ai-coach-fix`)

AI recovery coach page rewrite (optimize-existing-page skill). Ryan asked for it. **Live 2026-12-05** (merged in #279, 60ab7ebc; checked on the live site the same day). Link changes in it:

| # | Where | Before | After | Target | Undo |
|---|---|---|---|---|---|
| 1 | `ai_recovery_coach.html`, "What can an AI recovery coach help with?" | (no link) | "Craving SOS" linked in the first card, and in the related tools row | `/craving-sos/` | revert 0a33d4bd |
| 2 | same page, "What Anchor is not" box | (no link) | "recovery meeting" and "how to find a sponsor" linked | `/support/meetings/`, `/resources/resource/how-to-find-a-sponsor/` | as above |
| 3 | same page, pricing section | (no link) | "pricing page" linked; Premium button goes to pricing for signed-in members | `/accounts/pricing/` | as above |
| 4 | same page, related tools row | Recovery Community, Recovery Blog links | replaced with Craving SOS and Relapse Prevention Plan | `/craving-sos/`, `/relapse-prevention-plan/` | as above |

Undo everything: `git revert 0a33d4bd` (before merge), or revert the merge commit after.

Check in about 6 weeks: "ai sobriety coach" (9 impr, pos 6.2 on Dec 5) and the AI-search plan/price questions (pos 1.7-3.6).

## 2026-12-05 (part 6): commit 605953d8 (branch `claude/app-pages-fix`)

Alcohol and drug recovery app pages: hidden features and unbacked claims removed. Ryan asked for it. **Live 2026-12-05** (merged in #278, 30d4dbd2; checked on the live site the same day). Link changes in it:

| # | Where | Before | After | Target | Undo |
|---|---|---|---|---|---|
| 1 | `alcohol_recovery_app.html`, features list | "Recovery Groups" and "Accountability Challenges" items (no links) | "Meeting Finder" item, "AA meetings near you or online" linked | `/support/meetings/` | revert 605953d8 |
| 2 | `drug_addiction_recovery_app.html`, features list | "Recovery Groups" item (no link) | "Meeting Finder" item, "NA meetings near you or online" linked | `/support/meetings/na/` | as above |

The pages also changed (not links): groups, challenges, sponsors, anonymous posting, "24/7 community", unsourced "research shows" lines, "That Actually Works" and "our community includes…" were removed. The FAQ schema matches the visible FAQ on both.

## 2026-12-05 (part 5): commit 59c66061 (branch `claude/sober-grid-fix`)

Sober Grid alternative page rewrite (optimize-existing-page skill). Ryan asked for it. **Live 2026-12-05** (merged in #277, 27b4b465; checked on the live site the same day). Link changes in it:

| # | Where | Before | After | Target | Undo |
|---|---|---|---|---|---|
| 1 | `sober_grid_alternative.html`, "Why former Sober Grid members…" | (no link) | "free sobriety calculator" linked | `/sobriety-calculator/` | revert 59c66061 |

The page itself also changed (not links): the founder and shutdown facts were corrected to Wikipedia/AP (missing November 2021, remains found May 2023, App Store removal November 2023, no statement from the company; no causal claim, no age). Hidden features (groups, challenges, anonymous posting) were removed here and from the shared alcohol-app card. The FAQ schema matches the visible FAQ. Check in about 6 weeks: "sober grid" (108 impr, pos 10.1 on Dec 5) and "best sober grid alternative" (9, pos 5.4).

## 2026-12-05 (part 4): commit d314a0c8 (branch `claude/clean-time-trim`)

Clean time calculator page rewrite (optimize-existing-page skill). Ryan asked for it. **Live 2026-12-05** (merged in #276, e7793eaf; checked on the live site the same day). Link changes in it:

| # | Where | Before | After | Target | Undo |
|---|---|---|---|---|---|
| 1 | `clean_time_calculator.html`, key tags section | (no link) | "Make a free recovery medallion" line | `/sobriety-medallion-maker/` | revert d314a0c8 |

The page itself also changed (not links): title now leads with "Clean Date & Clean Time Calculator", new H1, duplicate sections merged (~1,650 → ~1,120 words), unsourced research lines removed, FAQ schema matches the visible FAQ. The sobriety-calculator and dopamine-guide links stay. Check in about 6 weeks: "clean date calculator" (190 impr, pos 7.9 on Dec 5) and "clean time calculator" (168, pos 7.9).

## 2026-12-05 (part 3): commit c2b7f527 (branch `claude/sobriety-calc-trim`)

Sobriety calculator page rewrite (optimize-existing-page skill). Ryan approved the title, heading and trim. **Live 2026-12-05** (merged in #275, 87ddf97c; checked on the live site the same day). Link changes in it:

| # | Where | Before | After | Target | Undo |
|---|---|---|---|---|---|
| 1 | `sobriety_calculator.html`, milestones section | (no link) | "Make a free sobriety medallion" line | `/sobriety-medallion-maker/` | revert c2b7f527 |
| 2 | same page | links inside the removed "clock, calendar or counter" section and the AA/Grapevine FAQ | removed with that copy; the clean-time calculator and app links stay in the FAQ | - | as above |

The page itself also changed (not links): new title and H1, body 2,425 → ~1,080 words, unsourced health claims removed, FAQ schema now matches the visible FAQ. Check in about 6 weeks: position and CTR for "sobriety calculator" (35 on Dec 5) and "sobriety calculator money saved" (8.8).

## 2026-12-05 (part 2): commit 176861b5 (branch `claude/orphans-and-guides`)

The report's structural fixes: orphan pages and resource guides 4 clicks deep. Ryan asked for both. **Live 2026-12-05** (merged in #274, 847bc0e6; checked on the live site the same day). Correction to the report: `/opioid-recovery-app/` is not an orphan. It 301s to the drug-addiction page on purpose (see `recovery_hub/sitemaps.py`).

| # | Where | Before | After | Target | Undo |
|---|---|---|---|---|---|
| 1 | `_related_tools.html` ("More Recovery Tools", on most landing pages) | card "Sobriety Counter App" → `/sobriety-counter-app/` (301 to the calculator, already in the block) | card "Drug Addiction Recovery App" | `/drug-addiction-recovery-app/` | revert 176861b5 |
| 2 | `sober_grid_alternative.html` tools grid | same "Sobriety Counter App" card | same swap | `/drug-addiction-recovery-app/` | as above |
| 3 | `sobriety_calculator.html` (2 links) | "MyRecoveryPal sobriety counter app" / "sobriety counter app" → `/sobriety-counter-app/`, which 301s back to the calculator | same text | `/` (the app) | as above |
| 4 | `base.html` footer | links to Sobriety Counter App, Mental Health Recovery App, Free AA App (all 301) | removed | (none) | as above; the redirects still work |
| 5 | `/resources/` hub (`resource_list.html` + `ResourceListView`) | guides reachable only through category pages | "All Recovery Guides" list of every active guide | each `/resources/resource/<slug>/` | delete the `{% if all_guides %}` block and the `all_guides` context |
| 6 | `relapse_prevention_plan.html`, FAQ answer 1 | "maps your personal triggers" | "personal triggers" linked | `/resources/resource/trigger-identification-worksheet/` | as above |
| 7 | same page, FAQ answer 2 | "coping strategies that work for you" | "coping strategies" linked | `/resources/resource/coping-skills-for-cravings/` | as above |

Undo everything: `git revert 176861b5` (before merge), or revert the merge commit after.

Check in about 6 weeks: Page indexing for the resource guides (were "Crawled - currently not indexed") and `/drug-addiction-recovery-app/` (666 impressions, pos 47.6 on Dec 5).

## 2026-12-05: commit 43b85dfa (branch `claude/internal-links-2026-12`)

From the internal-linking report of 2026-12-05 (`docs/internal-linking-2026-12-05.md` in the main checkout). Ryan approved all five rows. **Live 2026-12-05** (merged in #272, fd9a6dd5; checked on the live site the same day: all five present, Chula Vista's nearby row shows National City, Bonita, Imperial Beach, San Ysidro, Lemon Grove, Coronado).

| # | Where | Before | After | Target | Undo |
|---|---|---|---|---|---|
| 1 | `_court_meeting_cta.html`, logged-out branch (all meeting pages) | link text "Free printable sheet" | "Free AA attendance sheet for court" | `/court-ordered-meeting-attendance-sheet/` | revert 43b85dfa, or restore the old text on that line |
| 2 | same block | link text "How it works" | "Court-ordered meeting tracker" | `/court-ordered-meeting-tracker/` | as above |
| 3 | `_court_compliance_nudge.html` (finder and city pages) | button "Learn more" | "How court meeting tracking works" | `/court-ordered-meeting-tracker/` | as above |
| 4 | `_court_meeting_cta.html`, logged-out branch, online and hybrid meetings only | (no link) | added "· Proof of attendance for online meetings" | `/online-meetings-proof-of-attendance/` | delete the `{% if meeting.attendance_option != 'in_person' %}` block |
| 5 | `city_hub.html` + `hubs.nearby_cities()` + `views.city_hub` | (no links) | "Nearby cities" row: up to 6 closest hub cities in the same state, link text "AA meetings in <City>" (or "NA ...") | sibling city hub pages | delete the `{% if nearby_cities %}` block, or revert 43b85dfa |

Undo everything: `git revert -m 1 fd9a6dd5` (the merge commit on main).

Check in about 6 weeks: Search Console impressions and positions for `/online-meetings-proof-of-attendance/`, `/court-ordered-meeting-attendance-sheet/` ("aa attendance sheet for court"), and the top city pages (Chula Vista, Costa Mesa, Lakewood, Phoenix).
