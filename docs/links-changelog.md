# Internal links change log

Every internal-link change made from an internal-linking pass, with how to undo it. Newest first.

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
