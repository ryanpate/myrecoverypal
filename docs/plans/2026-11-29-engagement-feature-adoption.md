# Engagement and Feature Adoption Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Lead members from the sobriety counter into the pledge, the daily reading, a program lesson, Anchor and the court log, starting from their first session, and measure whether it works.

**Architecture:** Five small, independently shippable phases on the existing Django templates and views. A new `FeatureEvent` table records one row per member, feature and day, so every later phase can be judged. New logic lives in small new modules (`events.py`, `welcome.py`, `setup_checklist.py`, `today.py`) and existing views call into them; `views.py` and `models.py` grow as little as possible.

**Tech Stack:** Django 5.2, server-rendered templates, vanilla JS, the existing `ABTestingService`, Celery for the follow-up task, Capacitor shell (pages are served from the web, so only `www/index.html` needs an app release).

**Spec:** Part 1 of this document. Ryan approved it in conversation on 2026-11-29.

**How to run tests:** `DEBUG=True DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib python3 manage.py test <label>`. View tests use `@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)`. After adding a file under `static/css/pages/`, run `DEBUG=True python3 manage.py collectstatic --noinput` or template tests fail on the manifest lookup.

---

## Part 1: Approved design (2026-11-29)

### What production showed (580 members, `engagement_report`, 2026-11-29)

| Measure | Baseline |
|---|---|
| New members sent to the onboarding wizard | 0. `register_view` redirects to `accounts:progress`; nothing links to `accounts:onboarding` |
| Changed the generated username, last 239 signups | 0. No form or view lets a member change it |
| Avatar / bio / interests | 7% / 8% / 2 members |
| Sobriety date | 51% (50% of the last 239) |
| Nothing recorded in the first 7 days | 262 of 580 (45%) |
| Wrote something in week 1 (days 7 to 13): all / counter only / counter plus another feature | 22 of 538 (4%) / 1 of 108 / 18 of 114 |
| Wrote something in week 4 | 3 of 488 |
| First-week counter users who also used another feature | 126 of 242 (52%) |
| Messaged Anchor: ever / last 30 days | 21 / 3 |
| Anchor next-day follow-ups answered, 90 days | 2 of 33 |
| Chats opened from the hard check-in offer, 90 days | 0 |
| Free members reaching the 3-message cap, 90 days | 3 |
| Program enrolments / lessons completed / worksheets saved | 13 / 4 / 1 |
| Had a trial, then paid Premium | 187, then 0 |
| Paying members | 1 (Court, $29.99, 14 days after signup, had used check-ins and court attendance) |

Opening the app to look at the counter writes no row, so real return visits are unknown. Audio plays, reflection views, workbook downloads, Craving SOS visits and Anchor cap hits are not recorded either.

### Decisions

1. **Measure first.** Record feature use and one daily visit per member before changing behaviour.
2. **Profile.** One welcome screen right after signup (pick a name, add a start date), then a five-item checklist on Today. Tested against today's flow (straight to Today) with `ABTestingService`. Nothing is required. `is_profile_public` stays off by default.
3. **The name a member picks is their username.** It is the only name other members see.
4. **Pictures** come from the 24 medallion photos already in `static/images/badges/home/`. A photo upload stays optional. Illustrations need new artwork and are not in this plan.
5. **Recovery stage** is not asked. Program suggestions use the start date and the member's chosen focus.
6. **Today** becomes a path: compact counter, court card, pledge (which reveals today's reading), check-in (which reveals one suggested action).
7. **Anchor stays, repositioned.** It leaves the Premium lists, replies in place after a hard check-in, and its next-day note is also emailed. The chat page remains.
8. **Premium** shows as previews with what is free and what Premium adds. The Premium upsell on Today waits for a 3-day streak.
9. **Navigation.** Library gets a bottom-bar slot on web and in the app.

### Non-goals

- No change to prices, plans, trials or what Premium includes.
- No removal of the old `onboarding_view` or of groups, challenges or sponsors.
- No site-wide restyle of the roughly 90 page stylesheets. Token and global rules only, plus the pages named here.
- No new illustration or icon assets.

### Anti-goals

- Anything that pressures a member about their sobriety or legal situation: no countdowns, no shame copy, no forced fields.
- A paywall or upsell in a hard moment. Hard check-in, SOS and follow-up sessions stay free and unlimited.
- Burying the court funnel. A court signup must still land on the meeting log, and the court card must sit above the pledge.

---

## Global Constraints

- All "today" maths uses `timezone.localdate()`, never `timezone.now().date()`.
- No prices in any nav surface. Upgrade links go to `accounts:pricing`. Stripe-only links carry the `stripe-only` class.
- Every nav change updates all surfaces in the Navigation table of `CLAUDE.md` and keeps `apps/accounts/tests_nav.py` green.
- New entry points to groups, challenges or sponsors are wrapped in `{% if SHOW_GROUPS_CHALLENGES_SPONSORS %}`.
- Anything fixed to the bottom of a page clears the 56px member bottom bar.
- Body text contrast is at least 4.5:1 in light and dark mode. No text under 12px. Tap targets are at least 44px high.
- New UI uses existing tokens: `--cta-bg` for the primary action, `--panel-ink` for emphasis panels, `--radius-btn`, `--text-*`. No new hardcoded colours.
- Journal entries, check-in details and Anchor message text never appear in emails, push text, logs or `FeatureEvent`.
- Copy is plain and second person. Buttons are verb plus object in sentence case. No "I'll do this later"; use "Skip for now".
- Each phase ships as its own PR and leaves `apps.accounts` and `resources` tests passing.

## Review Focus

1. **A chosen name that already exists in another letter case, or contains spaces, emoji or an `@`.** The member sees a plain message and keeps their current name; never a 500. Test in Task 1.1.
2. **A court signup (`register_next` set) while assigned to the welcome variant.** They land on the court log, not the welcome screen. Test in Task 1.2.
3. **`record()` called for an anonymous user, twice on one day, or inside a request whose transaction later fails.** No exception, at most one row. Test in Task 0.6.
4. **A member with no start date, no check-ins and no enrolment opening Today.** Every block renders and `next_action` returns an action. Test in Task 2.3.
5. **A hard check-in when the Anthropic call fails or the key is missing.** The card shows the static opener and the reply box still works; no upgrade prompt. Test in Task 3.3.

---

## Phase 0A: Design and accessibility fixes

**Ships:** one PR. **Target ship date:** 2026-12-06. **Check date:** 2027-01-05.
**Success metric:** the Impeccable detector reports at most 4 findings on the ten files it flagged on 2026-11-29 (19 today), and the local page check (contrast under 4.5:1, text under 12px, targets under 24px) reports 0 on Today, check-in, Anchor and the reflection card at 375px in light and dark. This phase is not expected to move behaviour.

### Task 0.1: Type floor, heading steps and focus ring

**Files:**
- Modify: `static/css/main.css` (typography tokens near line 199; heading rules near line 1044; dark block near line 210)
- Modify: `static/css/pages/accounts__progress.css:372,698`
- Modify: `static/css/pages/accounts__onboarding.css:240,318`
- Test: `apps/core/test_design_tokens.py` (create)

**Interfaces:**
- Produces: tokens `--text-xs: 0.75rem`, `--focus-ring` (light `#1e4d8b`, dark `#8ab4f8`); global rule `:focus-visible`.

- [ ] **Step 1: Write the failing test**

```python
from pathlib import Path
from django.test import SimpleTestCase

CSS = Path('static/css')

class DesignTokenTest(SimpleTestCase):
    def test_tokens_and_focus_ring(self):
        main = (CSS / 'main.css').read_text()
        self.assertIn('--text-xs: 0.75rem;', main)
        self.assertIn('--focus-ring:', main)
        self.assertRegex(main, r':focus-visible\s*\{[^}]*outline:\s*2px solid var\(--focus-ring\)')

    def test_no_text_under_12px_on_today(self):
        progress = (CSS / 'pages/accounts__progress.css').read_text()
        self.assertNotIn('font-size: 0.7rem', progress)

    def test_no_misleading_faint_fallback(self):
        self.assertNotIn('#aaa', (CSS / 'pages/accounts__onboarding.css').read_text())
```

- [ ] **Step 2: Run it and confirm it fails** on the missing `--text-xs`.
- [ ] **Step 3: Edit `main.css`.** Add `--text-xs: 0.75rem;` above `--text-sm`. Add `--focus-ring` to `:root` and the dark block. Add `:focus-visible { outline: 2px solid var(--focus-ring) !important; outline-offset: 2px; }` (the `!important` is deliberate: 22 page stylesheets set `outline: none`). Add default sizes after the heading tracking rules: `h1 { font-size: var(--text-xl); } h2 { font-size: var(--text-lg); } h3 { font-size: var(--text-md); }`.
- [ ] **Step 4: Replace both `font-size: 0.7rem` in `accounts__progress.css` with `var(--text-xs)`, and both `var(--text-faint, #aaa)` in `accounts__onboarding.css` with `var(--text-faint)`.** Also remove the `#aaa` fallback at `onboarding.html:78`.
- [ ] **Step 5: Run the test (pass), then open `/accounts/progress/`, `/accounts/daily-checkin/` and `/resources/` at 375px and 1280px and confirm no heading grew past its container.** Page stylesheets that set their own heading sizes win over the new defaults; that is expected.
- [ ] **Step 6: Commit.**

### Task 0.2: Tap targets

**Files:**
- Modify: `static/css/base-inline.css` (append one rule)
- Modify: `apps/accounts/templates/accounts/progress.html:146,517`, `apps/accounts/templates/accounts/recovery_coach.html` (the 988, 911 and Details links), `apps/accounts/templates/court/dashboard.html` (both "View all" links)
- Test: `apps/accounts/test_today_a11y.py` (create)

**Interfaces:**
- Produces: utility class `.tap-target { display: inline-flex; align-items: center; min-height: 44px; }`.

- [ ] **Step 1: Write the failing test.** Log in a member, GET `accounts:progress`, and assert the slice of HTML around `Add more details` and around `Had a slip?` each contains `tap-target`.
- [ ] **Step 2: Run it and confirm it fails.**
- [ ] **Step 3: Add the `.tap-target` rule and the class on the links listed above.**
- [ ] **Step 4: Run the test (pass). Commit.**

### Task 0.3: Reflection card, error pages and the pal page

**Files:**
- Modify: `apps/accounts/templates/accounts/partials/_daily_thought.html` (style block lines 20 to 28)
- Modify: `templates/500.html:12,39-41,117`, `static/offline.html:221`
- Modify: `apps/accounts/templates/accounts/pal_dashboard.html:86`
- Modify: `apps/accounts/templates/accounts/profile.html:170`

- [ ] **Step 1: `_daily_thought.html`:** eyebrow becomes `font-size: var(--text-xs); letter-spacing: 0.04em; color: #fff;` and `.daily-thought-attr` colour becomes `#fff`. White on `#2e8059` is 4.6:1.
- [ ] **Step 2: `500.html`:** set `--primary-light` to `#1e4d8b`, delete the gradient-text rule on the heading (solid `#0e1322`), change the `<h3>` at line 117 to `<h2>`. `offline.html`: change the `<h3>` at line 221 to `<h2>`. Keep the visual size of both with their existing classes.
- [ ] **Step 3: `pal_dashboard.html:86`:** replace `color: #40916c` with `color: var(--text-muted)`.
- [ ] **Step 4: `profile.html:170`:** replace the "Limited" badge text with `Only you can see this` and add a sibling link `Change in settings` to `accounts:edit_profile`, shown only when `request.user == profile_user` (use the variable name the template already uses for the profile owner).
- [ ] **Step 5: Run `"$HOME/.claude/skills/impeccable/scripts/impeccable" detect <file>` on each of the five files and confirm the contrast, tiny-text, wide-tracking, skipped-heading and gradient-text findings are gone. Commit.**

### Task 0.4: Compact member footer and no upsell before a streak

**Files:**
- Modify: `templates/base.html:826` (footer tag), `static/css/base-inline.css` (after the footer rules near line 2217)
- Modify: `apps/accounts/views.py:1474` (`show_premium_cta` in `progress_view`)
- Test: `apps/accounts/test_today_a11y.py`

**Interfaces:**
- Produces: `<footer class="site-footer{% if user.is_authenticated %} site-footer--member{% endif %}">`.

- [ ] **Step 1: Write the failing tests**

```python
def test_member_footer_is_compact(self):
    html = self.client.get(reverse('accounts:progress')).content.decode()
    self.assertIn('site-footer--member', html)

def test_no_premium_upsell_before_a_three_day_streak(self):
    self.assertFalse(self.client.get(reverse('accounts:progress')).context['show_premium_cta'])

def test_premium_upsell_after_a_three_day_streak(self):
    for i in range(3):
        DailyPledge.objects.create(user=self.user, date=timezone.localdate() - timedelta(days=i))
    self.assertTrue(self.client.get(reverse('accounts:progress')).context['show_premium_cta'])
```

- [ ] **Step 2: Run them and confirm they fail.**
- [ ] **Step 3: Footer.** Add the class. CSS, inside `@media (max-width: 1024px)`: `.site-footer--member .footer-content, .site-footer--member .footer-apps-row, .site-footer--member .footer-support-banner { display: none; }`. The `.footer-bottom` row stays. Add a `.footer-member-links` row inside it, rendered only for signed-in members, with four links: Crisis Help (`core:crisis`), Privacy (`core:privacy`), Terms (`core:terms`), Contact (`core:contact`). Keep `padding-bottom` clearing the 56px bar.
- [ ] **Step 4: Upsell.** `show_premium_cta` also requires `max(context['pledge_streak'], context['current_streak']) >= 3`. `show_supporter_cta` keeps its current rule.
- [ ] **Step 5: Run the tests and `apps.accounts.test_anchor_conversion` (pass). Commit.**

### Task 0.5: App launch screen (ships with the next app release)

**Files:**
- Modify: `www/index.html:11,22-34,42-46,82`
- Create: `www/logo-white.svg` (copy of `static/images/logo-white.svg`)

- [ ] **Step 1:** body background becomes solid `#1e4d8b` (white text is 8.5:1). Remove `opacity: 0.8` from `.subtitle` and any opacity on `.status`.
- [ ] **Step 2:** replace the emoji tile (`<div class="logo">&#x1f91d;</div>` and its `.logo` rule) with `<img src="logo-white.svg" alt="" width="120">`.
- [ ] **Step 3:** run the detector on `www/index.html` (0 findings), then `npx cap sync ios && npx cap sync android`. Commit. Note in the PR that this file reaches members only in the next App Store and Play build.

---

## Phase 0B: Usage logging

**Ships:** one PR, with a migration. **Target ship date:** 2026-12-06. **Check date:** 2027-01-05.
**Success metric:** on the check date `engagement_report` prints, for the first time, members with a recorded visit on days 7 to 13 after signup. That number is the baseline every later phase is judged against. Also printed: distinct members per feature for audio plays, reflection views, Craving SOS, lesson views, Library views, workbook downloads and Anchor cap hits.

### Task 0.6: `FeatureEvent` and `record()`

**Files:**
- Create: `apps/accounts/event_models.py`, `apps/accounts/events.py`
- Modify: `apps/accounts/models.py` (re-export at the end of the file, same pattern as `court_models`)
- Create: migration `apps/accounts/migrations/0082_feature_event.py` (via `makemigrations`)
- Test: `apps/accounts/test_events.py` (create)

**Interfaces:**
- Produces:
  - `FeatureEvent(user FK related_name='feature_events', feature CharField(40), slug CharField(120, blank), day DateField, created_at auto_now_add)`, `unique_together = ('user', 'feature', 'slug', 'day')`, index on `('feature', 'day')`.
  - `events.record(user, feature: str, slug: str = '') -> bool`. One row per member, feature, slug and local day. Returns True when a row was created. Never raises.
  - `events.FEATURES = ('visit', 'audio_play', 'reflection_view', 'program_day_view', 'library_view', 'sos_view', 'workbook_download', 'anchor_cap_hit', 'welcome_shown', 'welcome_skipped', 'setup_item', 'setup_dismissed')`.

- [ ] **Step 1: Write the failing tests**

```python
class RecordTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('Friend1234', 'f@example.com', 'pw')

    def test_one_row_per_member_feature_slug_day(self):
        self.assertTrue(record(self.user, 'audio_play', 'urge-surfing'))
        self.assertFalse(record(self.user, 'audio_play', 'urge-surfing'))
        self.assertEqual(FeatureEvent.objects.count(), 1)
        self.assertEqual(FeatureEvent.objects.get().day, timezone.localdate())

    def test_anonymous_and_unknown_feature_are_ignored(self):
        self.assertFalse(record(AnonymousUser(), 'visit'))
        self.assertFalse(record(self.user, 'not_a_feature'))
        self.assertEqual(FeatureEvent.objects.count(), 0)

    def test_never_raises_and_does_not_break_the_callers_transaction(self):
        with transaction.atomic():
            with mock.patch.object(FeatureEvent.objects, 'get_or_create', side_effect=IntegrityError):
                self.assertFalse(record(self.user, 'visit'))
            User.objects.filter(pk=self.user.pk).update(bio='still works')
        self.assertEqual(User.objects.get(pk=self.user.pk).bio, 'still works')
```

- [ ] **Step 2: Run them and confirm they fail** on the missing module.
- [ ] **Step 3: Implement the model, the re-export and `record()`.** `record()` wraps `get_or_create` in its own `transaction.atomic()` savepoint and catches `Exception`, logging at warning level with the feature name only.
- [ ] **Step 4: `python3 manage.py makemigrations accounts -n feature_event`, run the tests (pass). Commit.**

### Task 0.7: Call sites

**Files:**
- Modify: `apps/accounts/views.py` (`progress_view` line 1247; `coach_send_message` cap branch near line 5286)
- Modify: `resources/audio_views.py` (`audio_play`), `resources/reflection_views.py` (`reflection_detail`), `resources/program_views.py` (`program_day`), `resources/views.py` (`ResourceListView.get_context_data`, line 55), `resources/worksheet_views.py` (`workbook_pdf`), `apps/core/views.py` (`CravingSOSView.get_context_data`)
- Test: `apps/accounts/test_events.py`, `resources/test_events.py` (create)

**Interfaces:**
- Consumes: `events.record(user, feature, slug='')`.

| View | Call |
|---|---|
| `progress_view`, on every GET | `record(request.user, 'visit')` |
| `audio_play`, after the access check passes | `record(request.user, 'audio_play', track.slug)` |
| `reflection_detail` | `record(request.user, 'reflection_view', reflection.slug)` |
| `program_day`, just before the final `render` | `record(request.user, 'program_day_view', f'{slug}:{day}')` |
| `ResourceListView.get_context_data` | `record(self.request.user, 'library_view')` |
| `CravingSOSView` | `record(self.request.user, 'sos_view')` |
| `workbook_pdf` | `record(request.user, 'workbook_download')` |
| `coach_send_message`, when `reason == 'upgrade_required'` | `record(request.user, 'anchor_cap_hit')` |

- [ ] **Step 1: Write one failing test per row.** Each logs a member in, requests the URL once, and asserts `FeatureEvent.objects.filter(user=user, feature=<feature>).count() == 1`. For the cap test, create three routine `CoachMessage` rows first and assert the response is 429. For `audio_play`, use a free `AudioTrack` with a stub file as `resources/test_audio.py` does.
- [ ] **Step 2: Run them and confirm they fail.**
- [ ] **Step 3: Add the eight calls.**
- [ ] **Step 4: Run `apps.accounts.test_events resources.test_events resources.test_audio resources.test_reflections resources.test_programs` (pass). Commit.**

### Task 0.8: Report the new events

**Files:**
- Modify: `apps/accounts/management/commands/engagement_report.py`
- Modify: `apps/accounts/test_engagement_report.py`

- [ ] **Step 1: Extend the test.** Create `FeatureEvent` rows for one member (`visit` on signup day and on day 8, one `reflection_view`) and assert the report contains `Returned in week 1 (any visit, days 7-13): 1/` and `reflection_view` with `1/3`.
- [ ] **Step 2: Run it and confirm it fails.**
- [ ] **Step 3: Implement.** Load `FeatureEvent` rows into the existing `load_activity()` map (feature name as the key, `day` as the date). Add to section 5 two lines computed from `visit` rows only: week 1 and week 4 return. Remove from `NOT_TRACKED` the items now recorded, and add a line stating the date logging began (the earliest `FeatureEvent.day`), because earlier cohorts have no visit rows.
- [ ] **Step 4: Run the test (pass). Commit.**

---

## Phase 1: Welcome screen and setup checklist

**Ships:** one PR, behind the `welcome_flow` test (50/50). **Target ship date:** 2026-12-13. **First read:** 2027-01-12. **Decision date:** 2027-03-15 (about 85 signups a month means roughly 125 members per arm by then).
**Success metrics, welcome arm against control:**

| Metric | Baseline | Target |
|---|---|---|
| New members with a chosen name | 0% | 40% |
| New members with a start date | 50% | 70% |
| New members with nothing recorded in 7 days | 45% | 30% |
| Returned in week 1 (visit, days 7 to 13) | from Phase 0B | higher than control |

**Court guard:** court signups that reach the meeting log within the first session must not fall (4 members have logged attendance; watch the count monthly).

### Task 1.1: Choosing a name

**Files:**
- Modify: `apps/accounts/username_generator.py`
- Test: `apps/accounts/test_handles.py` (create)

**Interfaces:**
- Produces:
  - `is_default_username(username: str) -> bool` (matches `^(Friend|NewMember|Recovering|Hopeful|Brave|Strong|Anchored|Steady|Rising|OneDay)\d{4,8}$`).
  - `suggest_handles(n: int = 3) -> list[str]`. Adjective plus noun with no digits (for example `SteadyHeron`), all currently unused.
  - `clean_handle(raw: str, user) -> str`. Returns the stripped name or raises `ValidationError` with one of the messages below.

| Input | Message |
|---|---|
| Fewer than 3 or more than 20 characters | `Use 3 to 20 characters.` |
| Anything outside letters, numbers and underscore | `Use letters, numbers and underscores only.` |
| Taken by another member, in any letter case | `That name is taken. Try another.` |
| `admin`, `support`, `staff`, `moderator`, `anchor`, `myrecoverypal`, in any case | `That name isn't available.` |

- [ ] **Step 1: Write the failing tests**

```python
def test_suggestions_are_unused_and_have_no_digits(self):
    names = suggest_handles(3)
    self.assertEqual(len(set(names)), 3)
    for name in names:
        self.assertRegex(name, r'^[A-Za-z]{6,20}$')
        self.assertFalse(User.objects.filter(username__iexact=name).exists())

def test_clean_handle_messages(self):
    User.objects.create_user('QuietRiver', 'a@example.com', 'pw')
    me = User.objects.create_user('Friend1234', 'b@example.com', 'pw')
    cases = {'ab': 'Use 3 to 20 characters.', 'has space': 'Use letters, numbers and underscores only.',
             'me@x.com': 'Use letters, numbers and underscores only.', 'sam🙂': 'Use letters, numbers and underscores only.',
             'quietriver': 'That name is taken. Try another.', 'Admin': "That name isn't available."}
    for raw, message in cases.items():
        with self.assertRaisesMessage(ValidationError, message):
            clean_handle(raw, me)
    self.assertEqual(clean_handle('  Sam_91 ', me), 'Sam_91')
    self.assertEqual(clean_handle('friend1234', me), 'friend1234')   # their own name, new casing

def test_is_default_username(self):
    self.assertTrue(is_default_username('Hopeful2291'))
    self.assertFalse(is_default_username('SteadyHeron'))
```

- [ ] **Step 2: Run them and confirm they fail.**
- [ ] **Step 3: Implement.** Word lists: about 20 calm adjectives and 20 nature nouns, none tied to a substance, a diagnosis or a faith. Replace the regex in `engagement_report.py` with `is_default_username`.
- [ ] **Step 4: Run the tests and `apps.accounts.test_engagement_report` (pass). Commit.**

### Task 1.2: The `welcome_flow` test and where signup lands

**Files:**
- Create: `apps/accounts/welcome.py`
- Modify: `apps/accounts/ab_testing.py` (`CONVERSION_TYPES`, `TEST_CONVERSIONS`), `apps/accounts/views.py:160,258` (the two fall-through redirects in `register_view`), `apps/accounts/events.py`
- Create: `apps/accounts/management/commands/init_welcome_test.py` (copy the shape of `init_trial_test.py`, including `--stop`)
- Create: migration for the new conversion choices (via `makemigrations`)
- Test: `apps/accounts/test_welcome_flow.py` (create)

**Interfaces:**
- Produces:
  - `welcome.TEST_NAME = 'welcome_flow'`, variants `'control'` and `'welcome'`, weight 1 each.
  - `welcome.variant_for(user) -> str | None` (assigns on first call; None when the test is not running).
  - `welcome.in_welcome_arm(user) -> bool` (reads the assignment, never assigns).
  - `welcome.destination_after_signup(user) -> str`: `'accounts:welcome'` for the welcome arm, otherwise `'accounts:progress'`.
  - New conversion types `chose_name`, `first_pledge`; `TEST_CONVERSIONS['welcome_flow'] = ['completed_onboarding', 'chose_name', 'first_pledge', 'first_checkin', 'day_1_return', 'day_7_return']`.
  - `events.record_visit(user)`: calls `record(user, 'visit')` and, for members in the test, tracks `day_1_return` on a visit 1 to 3 days after `date_joined` and `day_7_return` on a visit 7 to 13 days after.

- [ ] **Step 1: Write the failing tests**

```python
def test_welcome_arm_lands_on_the_welcome_screen(self):      # force the arm with an ABTestAssignment
    self.assertRedirects(self.signup(), reverse('accounts:welcome'), fetch_redirect_response=False)

def test_control_arm_lands_on_today(self):
    self.assertRedirects(self.signup(), reverse('accounts:progress'), fetch_redirect_response=False)

def test_court_signup_keeps_its_destination_in_the_welcome_arm(self):
    session = self.client.session; session['register_next'] = reverse('accounts:court_attendance_create'); session.save()
    self.assertRedirects(self.signup(), reverse('accounts:court_attendance_create'), fetch_redirect_response=False)

def test_no_running_test_means_today(self):
    ABTest.objects.filter(name='welcome_flow').update(is_active=False)
    self.assertRedirects(self.signup(), reverse('accounts:progress'), fetch_redirect_response=False)

def test_day_7_return_is_tracked_once(self):
    User.objects.filter(pk=self.user.pk).update(date_joined=timezone.now() - timedelta(days=8))
    record_visit(self.user); record_visit(self.user)
    self.assertEqual(ABTestConversion.objects.filter(conversion_type='day_7_return').count(), 1)
```

`register_view` already treats a `register_next` starting with `/accounts/court/` specially (line 100); leave that branch as it is.

- [ ] **Step 2: Run them and confirm they fail.**
- [ ] **Step 3: Implement.** In `register_view`, call `welcome.variant_for(user)` once after the subscription is created, so every signup is assigned, and replace only the two final `return redirect('accounts:progress')` lines with `return redirect(welcome.destination_after_signup(user))`. The Dry January and `register_next` redirects above them are untouched. `progress_view` switches from `record(request.user, 'visit')` to `record_visit(request.user)`. Track `first_pledge` in `pledge_today` and `first_checkin` in `quick_checkin` and `daily_checkin_view` through a helper `welcome.track(user, event)` that never raises.
- [ ] **Step 4: Run the tests plus `apps.accounts.test_card_trial` (pass). Commit.**

### Task 1.3: The welcome screen

**Files:**
- Create: `apps/accounts/templates/accounts/welcome.html`, `static/css/pages/accounts__welcome.css`
- Modify: `apps/accounts/views.py` (add `welcome_view`), `apps/accounts/urls.py` (`path('welcome/', views.welcome_view, name='welcome')`), `templates/base.html` (wrap the nav, the bottom bars and the footer in `{% if not bare_page %}`)
- Test: `apps/accounts/test_welcome_flow.py`

**Interfaces:**
- Consumes: `suggest_handles`, `clean_handle`, `welcome.track`, `events.record`.
- Produces: `welcome_view(request)`; context `suggestions`, `bare_page=True`.

**Exact copy:**

| Element | Text |
|---|---|
| Page title | `Welcome` |
| Heading | `Two quick things, then you're in` |
| Name label | `What should we call you?` |
| Name helper | `Other members see this name, never your email or real name. Pick one you'd be glad to hear at a meeting.` |
| Suggestion buttons | the three names; a text button `Show three more` |
| Date label | `When did you start?` |
| Date helper | `Today counts. You can change this any time.` |
| Date shortcut | `I'm starting today` |
| Primary button | `Go to Today` |
| Skip link | `Skip for now` |
| Footnote | `Nothing here is public. Your profile stays private unless you change it.` |

- [ ] **Step 1: Write the failing tests**

```python
def test_welcome_saves_name_and_date(self):
    self.client.post(reverse('accounts:welcome'), {'handle': 'SteadyHeron', 'sobriety_date': '2026-11-01'})
    self.user.refresh_from_db()
    self.assertEqual((self.user.username, str(self.user.sobriety_date)), ('SteadyHeron', '2026-11-01'))
    self.assertTrue(self.user.has_completed_onboarding)

def test_bad_name_shows_the_message_and_keeps_the_date(self):
    response = self.client.post(reverse('accounts:welcome'), {'handle': 'a b', 'sobriety_date': '2026-11-01'})
    self.assertContains(response, 'Use letters, numbers and underscores only.')
    self.assertContains(response, 'value="2026-11-01"')

def test_blank_form_and_skip_both_reach_today(self):
    self.assertRedirects(self.client.post(reverse('accounts:welcome'), {}), reverse('accounts:progress'))
    self.assertTrue(FeatureEvent.objects.filter(feature='welcome_skipped').exists())

def test_future_date_is_ignored(self):
    self.client.post(reverse('accounts:welcome'), {'sobriety_date': '2999-01-01'})
    self.assertIsNone(User.objects.get(pk=self.user.pk).sobriety_date)

def test_page_has_no_nav_or_footer(self):
    html = self.client.get(reverse('accounts:welcome')).content.decode()
    self.assertNotIn('id="mobileBottomNav"', html); self.assertNotIn('<footer', html)
```

- [ ] **Step 2: Run them and confirm they fail.**
- [ ] **Step 3: Implement.** GET records `welcome_shown`. POST saves whichever of the two fields is present and valid, sets `recovery_start_date` when it is empty, sets `has_completed_onboarding`, tracks `chose_name` and `completed_onboarding`, and redirects to `accounts:progress`. A POST with neither field records `welcome_skipped`. A member who already has `has_completed_onboarding` is redirected to Today. Layout: one centred column, max-width 420px, inputs 48px high, the primary button full width with `--cta-bg`, the skip link a `.tap-target`. The date keeps an existing `sobriety_date` (carried from the calculator) pre-filled. Inside the iOS and Android shells, pad with `env(safe-area-inset-*)`.
- [ ] **Step 4: `collectstatic`, run the tests (pass), then check the page at 375px in light and dark and in the iOS simulator. Commit.**

### Task 1.4: Checklist data

**Files:**
- Create: `apps/accounts/setup_checklist.py`
- Test: `apps/accounts/test_setup_checklist.py` (create)

**Interfaces:**
- Consumes: `is_default_username`, `events.record`, `FeatureEvent`.
- Produces:
  - `FOCUS_CHOICES = [('alcohol', 'Alcohol'), ('opioids', 'Opioids'), ('stimulants', 'Stimulants'), ('cannabis', 'Cannabis'), ('gambling', 'Gambling'), ('family', "Someone I love is struggling"), ('court', 'I need to log meetings for court')]`.
  - `setup_items(user) -> list[dict]`, in this order, each `{'key', 'label', 'hint', 'done', 'url'}`:

| key | label | hint | done when |
|---|---|---|---|
| `name` | `Pick your name` | `So the feed doesn't call you {username}` | `not is_default_username(user.username)` |
| `date` | `Add your start date` | `Starts your day counter` | `user.sobriety_date` |
| `reason` | `Say who it's for` | `Shows on your daily pledge` | `user.pledge_reason` |
| `picture` | `Choose a picture` | `A medallion works. No photo needed` | `user.avatar` |
| `focus` | `Tell us what you're working on` | `We'll suggest one program` | `user.interests` |

  - `setup_summary(user) -> dict | None`: `{'items', 'done', 'total': 5}`, or None when all five are done, the member dismissed it (`setup_dismissed` event exists), or `welcome.in_welcome_arm(user)` is False.

- [ ] **Step 1: Write the failing tests.** A new member in the welcome arm gets `done == 0`; setting `pledge_reason` makes it 1; a control-arm member gets None; a dismissed member gets None; all five done gets None.
- [ ] **Step 2: Run them and confirm they fail.**
- [ ] **Step 3: Implement.** `url` is `reverse('accounts:setup_item', args=[key])`.
- [ ] **Step 4: Run the tests (pass). Commit.**

### Task 1.5: Checklist card and the five one-field pages

**Files:**
- Create: `apps/accounts/templates/accounts/partials/_setup_checklist.html`, `apps/accounts/templates/accounts/setup_item.html`, `static/css/pages/accounts__setup_item.css`
- Modify: `apps/accounts/views.py` (add `setup_item_view`, `setup_dismiss`; `progress_view` adds `context['setup'] = setup_summary(request.user)`), `apps/accounts/urls.py` (`setup/<str:key>/` named `setup_item`; `setup/dismiss/` named `setup_dismiss`, declared first), `apps/accounts/templates/accounts/progress.html` (include the card after the check-in card)
- Modify: `apps/accounts/court_service.py:197` (`progress_card`)
- Modify: `resources/templatetags/resources_programs.py` (`program_progress_card`), `resources/program_service.py` (add `suggested_program`)
- Test: `apps/accounts/test_setup_checklist.py`, `resources/test_programs.py`

**Interfaces:**
- Consumes: `setup_items`, `clean_handle`, `FOCUS_CHOICES`.
- Produces:
  - `setup_item_view(request, key)`: GET shows one field; POST saves it, records `setup_item` with `slug=key`, and redirects to `accounts:progress`.
  - `resources.program_service.suggested_program(user) -> Program | None`: the first of the member's `interests` that has a track (`alcohol-14-days`, `opioids-14-days`, `stimulants-14-days`, `cannabis-14-days`, `gambling-14-days`, `family-and-friends`); otherwise `first-30-days` when there is no start date or 30 days or fewer; otherwise None.
  - `progress_card(user)` also returns a card when `'court' in (user.interests or [])`.

**Exact copy:** card heading `Make it yours · {done} of 5`; dismiss button `aria-label="Hide this list"`; each one-field page uses the item's label as its heading, a `Save` button and a `Back to Today` link. The picture page shows the 24 medallions as a grid of 72px buttons (each `aria-label` is the medallion name) above `Or upload a photo`.

- [ ] **Step 1: Write the failing tests**

```python
def test_card_shows_progress_for_the_welcome_arm(self):
    self.assertContains(self.client.get(reverse('accounts:progress')), 'Make it yours · 0 of 5')

def test_choosing_a_medallion_sets_the_avatar(self):
    self.client.post(reverse('accounts:setup_item', args=['picture']), {'medallion': 'lighthouse'})
    self.assertTrue(User.objects.get(pk=self.user.pk).avatar.name.endswith('.webp'))

def test_unknown_medallion_or_key_changes_nothing(self):
    self.assertEqual(self.client.post(reverse('accounts:setup_item', args=['picture']), {'medallion': '../x'}).status_code, 400)
    self.assertEqual(self.client.get(reverse('accounts:setup_item', args=['nope'])).status_code, 404)

def test_court_focus_turns_on_the_court_card(self):
    self.client.post(reverse('accounts:setup_item', args=['focus']), {'focus': ['court']})
    self.assertIsNotNone(self.client.get(reverse('accounts:progress')).context['court_card'])

def test_focus_picks_the_program(self):          # resources/test_programs.py
    user.interests = ['opioids']; self.assertEqual(suggested_program(user).slug, 'opioids-14-days')
    user.interests = []; user.sobriety_date = None; self.assertEqual(suggested_program(user).slug, 'first-30-days')
```

- [ ] **Step 2: Run them and confirm they fail.**
- [ ] **Step 3: Implement.** The picture page reads the medallion file from `static/images/badges/home/<name>.webp` through `django.contrib.staticfiles.finders.find`, accepts only names in the fixed list of 24, and saves it with `user.avatar.save(f'medallion-{name}.webp', ContentFile(data))` so every existing avatar template works unchanged. An uploaded photo goes through `image_utils.validate_image` as Edit Profile does. `focus` saves only keys from `FOCUS_CHOICES`. `program_progress_card` uses `suggested_program(user)` where it now hardcodes `first-30-days`, keeping its "no enrolment yet" condition.
- [ ] **Step 4: Add a `Name` field to Edit Profile** (`UserProfileForm` gains a non-model `handle` field validated with `clean_handle` and saved to `username`), so control-arm and existing members can change theirs. Test: posting `handle=QuietRiver` to `accounts:edit_profile` changes the username and redirects to the new profile URL.
- [ ] **Step 5: `collectstatic`, run `apps.accounts.test_setup_checklist apps.accounts.tests_nav resources.test_programs` (pass). Check each one-field page at 375px in light and dark. Commit.**

### Task 1.6: Start the test and report it

**Files:**
- Modify: `apps/accounts/management/commands/engagement_report.py`, `apps/accounts/test_engagement_report.py`
- Modify: `CLAUDE.md` (A/B Testing section: one paragraph on `welcome_flow`, `init_welcome_test`, and the decision date)

- [ ] **Step 1: Extend the report test** to assert a section `WELCOME TEST` listing each variant with members assigned, chosen name, start date, nothing-in-7-days and week-1 visit counts.
- [ ] **Step 2: Implement the section** from `ABTestAssignment` rows for `welcome_flow` joined to the member map the command already builds.
- [ ] **Step 3: Run the test (pass). Commit.** After deploy, Ryan (or Claude, when asked) runs `python manage.py init_welcome_test` in a Railway shell.

---

## Phase 2: Today as a path

**Ships:** one PR. **Target ship date:** 2026-12-20. **Check date:** 2027-01-19.
**Success metrics:**

| Metric | Baseline | Target |
|---|---|---|
| Members who pledge on a day and open that day's reading | measured by Phase 0B before this ships | 30% |
| First-week counter users who also use another feature | 52% (126 of 242) | 65% |
| Lessons completed per month | 4 in total, ever | 20 |
| Court members who see the court card without scrolling at 375px | no (card is below the counter at about 1,400px) | yes |

### Task 2.1: Compact counter and the new order

**Files:**
- Create: `apps/accounts/templates/accounts/partials/_counter_strip.html`
- Modify: `apps/accounts/templates/accounts/progress.html` (tab bar lines 24 to 32; milestone card lines 184 to 233; includes at lines 235 to 239), `static/css/pages/accounts__progress.css`
- Test: `apps/accounts/test_today_path.py` (create)

**Order on the page, top to bottom:** start-date prompt (members with no date) or counter strip; Anchor follow-up and milestone medallion cards (unchanged conditions); court card; pledge card; check-in card; setup checklist; evening card; Dry January card; insights; Premium or supporter card; slip log link.

**Counter strip:** one row, `Day {days_sober}` in `--text-xl`, then `{days_to_milestone} days to your {next_milestone}-day medallion`, a 6px progress bar, and a 44px link `Make a medallion` to `accounts:milestone_badge_creator`. On a milestone day the existing full celebration card renders in its place. Uses `--panel-ink` with white text.

- [ ] **Step 1: Write the failing tests**

```python
def order(html, *markers):
    return [html.index(m) for m in markers]

def test_counter_then_court_then_pledge_then_checkin(self):
    html = self.court_client.get(reverse('accounts:progress')).content.decode()
    positions = order(html, 'class="counter-strip"', 'id="courtCard"', 'id="pledgeCard"', 'id="checkinFormCard"')
    self.assertEqual(positions, sorted(positions))

def test_tabs_and_quote_card_are_gone_from_today(self):
    html = self.client.get(reverse('accounts:progress')).content.decode()
    self.assertNotIn('landing-tabs', html); self.assertNotIn('daily-thought-panel', html)

def test_member_without_a_date_sees_the_prompt_not_the_strip(self):
    html = self.new_client.get(reverse('accounts:progress')).content.decode()
    self.assertNotIn('counter-strip', html); self.assertIn('When did your recovery start?', html)
```

The court card partial's root element is `<div class="court-card" id="courtCard">`.

- [ ] **Step 2: Run them and confirm they fail.**
- [ ] **Step 3: Implement the strip and reorder the template.** Delete the tab bar markup, its JS and the `.landing-tab*` rules. Remove the `_daily_thought.html` include from Today only; the social feed keeps it. `CourtLoggerReturnVisitTest` in `tests_nav.py` must still pass.
- [ ] **Step 4: Run `apps.accounts.test_today_path apps.accounts.tests_nav apps.accounts.test_daily_content` (pass). Check 375px, 768px and 1280px in light and dark. Commit.**

### Task 2.2: The pledge reveals today's reading

**Files:**
- Create: `apps/accounts/templates/accounts/partials/_todays_reading.html`
- Modify: `apps/accounts/views.py` (`progress_view` context, `pledge_today` response), `apps/accounts/templates/accounts/progress.html` (inside `#pledgeDone`; pledge JS near line 563)
- Test: `apps/accounts/test_today_path.py`

**Interfaces:**
- Consumes: `resources.reflections.todays_reflection()`, `resources.audio_views.track_for_reflection(reflection)`.
- Produces: context `todays_reading = {'title', 'excerpt', 'url', 'listen_url'}` (`excerpt` is the first 140 characters of `reflection.preview`, cut at a word; `listen_url` is None when there is no narration); `pledge_today` JSON gains `"reading": {same keys}`.

**Exact copy:** label `Today's reading · 2 min`; buttons `Read` and `Listen`; before the pledge the block is hidden.

- [ ] **Step 1: Write the failing tests.** (a) A member who has pledged today sees `Today's reading` and the reflection's title inside the slice starting at `id="pledgeDone"`. (b) A member who has not pledged has the block with the `hidden` attribute. (c) `POST accounts:pledge_today` returns JSON whose `reading.url` equals `reverse('resources:reflection_detail', args=[todays_reflection().slug])`.
- [ ] **Step 2: Run them and confirm they fail.**
- [ ] **Step 3: Implement.** The pledge JS unhides the block on success and moves focus to its heading. Today's reading is free for everyone, so no lock or Premium label appears here.
- [ ] **Step 4: Run the tests and `apps.accounts.tests` pledge tests (pass). Commit.**

### Task 2.3: The check-in reveals one suggested action

**Files:**
- Create: `apps/accounts/today.py`, `apps/accounts/templates/accounts/partials/_next_action.html`
- Modify: `apps/accounts/views.py` (`progress_view` context; `quick_checkin` JSON at line 1173), `apps/accounts/templates/accounts/progress.html` (check-in done bar and the JS at line 1058)
- Test: `apps/accounts/test_today_path.py`

**Interfaces:**
- Consumes: `court_service.progress_card`, `resources.program_service.suggested_program`, `active_enrollment`, `get_progress`.
- Produces: `today.next_action(user, checkin) -> dict` with keys `kind`, `title`, `body`, `url`, `cta`. First match wins:

| kind | When | title | cta → url |
|---|---|---|---|
| `support` | `checkin.needs_support()` | `That sounds like a hard day` | existing Anchor and audio block (Phase 3 makes it inline) |
| `court` | court card exists and `week_count < required_per_week` | `{week_count} of {required_per_week} meetings logged this week` | `Log a meeting` → court log |
| `lesson` | enrolled with a lesson open today, or `suggested_program(user)` is not None | `Day {n}: {lesson title}` (or `{program title}: start Day 1`) | `Start · 5 min` → lesson or program page |
| `journal` | otherwise | `Two lines about today` | `Open journal` → `journal:create_entry` |

- [ ] **Step 1: Write the failing tests.** One per row, calling `next_action` directly with built fixtures, plus: a member with no start date, no enrolment and no interests gets `kind == 'lesson'` (First 30 Days); a member 400 days in with nothing else gets `kind == 'journal'`; `quick_checkin`'s JSON contains `next_action.kind`; a member who already checked in today sees the block on load.
- [ ] **Step 2: Run them and confirm they fail.**
- [ ] **Step 3: Implement.** For `support`, the template keeps the existing `#homeAnchorPrompt` and `#homeSupportAudio` elements so current behaviour is unchanged. For the others, the JS fills title, body and link from `data.next_action` and shows the block under the done bar.
- [ ] **Step 4: Run `apps.accounts.test_today_path apps.accounts.test_anchor_conversion apps.accounts.test_court_engagement` (pass). Check a normal and a hard check-in at 375px. Commit.**

---

## Phase 3: Navigation, Library previews and Anchor in place

**Ships:** three PRs (3.1; 3.2; 3.3 with 3.4). **Target ship date:** 2027-01-03. **Check date:** 2027-02-02.
**Success metrics:**

| Metric | Baseline | Target |
|---|---|---|
| Members opening the Library per week | measured by Phase 0B | double |
| Members messaging Anchor per 30 days | 3 | 15 |
| Hard check-ins that get a reply to Anchor | 0 of about 33 in 90 days | 5 of 30 |
| Next-day follow-ups answered | 2 of 33 | 6 of 30 |
| Court attendance loggers per month | 4 members in total | not lower |

### Task 3.1: Library in the bottom bars; Anchor out of the Premium lists

**Files:**
- Modify: `templates/base.html` (web bar lines 731 to 744; native tabs lines 764 to 786; Anchor entries at lines 339, 547 and 661), `templates/partials/_resources_nav_dropdown.html:23`, `resources/templates/resources/_toolkit.html:49`, `static/css/base-inline.css` (bottom-bar columns), `apps/accounts/tests_nav.py`, `CLAUDE.md` (Navigation table)

**After the change:**

| Surface | Contents |
|---|---|
| Web bottom bar | Today, Meetings, Library, Community, Me |
| Native tabs | `today`, `meetings`, `library`, `community`, `profile`. The alerts badge (`id="nativeTabNotifBadge"`) moves onto the Profile tab; the profile page shows a `Notifications` row first |
| Tools dropdown, account dropdown, mobile menu | `Anchor` sits under Free Tools as `Anchor (free to try)`, linking as today (`accounts:recovery_coach` signed in, `core:ai_recovery_coach` signed out). The Premium group keeps one row: `Anchor, 20 messages a day` |
| Library hub | `Anchor` row moves to the toolkit list with the tag `3 free messages a day` |

- [ ] **Step 1: Update the tests first.** `SimplifiedNavTest.test_web_bottom_bar` expects the five labels; `test_native_tabs` expects the five `data-tab` values above and still no `coach`; `LibraryToolsNavTest` asserts the Free Tools slice of the dropdown contains `Anchor` and the hub's toolkit slice contains `3 free messages a day`. Use the existing `_region` helper.
- [ ] **Step 2: Run them and confirm they fail.**
- [ ] **Step 3: Make the template and CSS changes.** The Library link is `resources:list`, active when `request.resolver_match.namespace == 'resources'`. Five items must fit at 320px: labels at `var(--text-xs)`, equal columns.
- [ ] **Step 4: Run `apps.accounts.tests_nav` (pass). Check the bar at 320px and 375px, and the native tabs in the iOS simulator. Update the Navigation table in `CLAUDE.md`. Commit.**

### Task 3.2: Library hub "For you today" and previews in place of locks

**Files:**
- Modify: `resources/views.py` (`ResourceListView.get_context_data`), `resources/templates/resources/_toolkit.html`, `resources/templates/resources/reflections/index.html:58,83`, `resources/templates/resources/audio/index.html:40`, `resources/templates/resources/audio/detail.html:57`, `resources/templates/resources/reflections/detail.html:65`
- Test: `resources/test_premium_gating.py`, `apps/accounts/tests_nav.py`

**Interfaces:**
- Consumes: `todays_reflection()`, `suggested_program(user)`, `active_tracks()`.
- Produces: hub context `for_you = {'reading', 'program', 'audio'}` (`audio` is the first free track in the `cravings` category).

**Exact copy:**

| Place | Text |
|---|---|
| Hub block heading | `For you today` |
| Row chip on a Premium item that has a preview | `Preview` |
| Row chip on a free item | `Free` |
| Line above Premium rows (free members) | `Free: today's reading, every craving session and the first week of each program. Premium adds the rest.` |
| Locked detail page heading | `This one is part of Premium` followed by the existing preview player or first paragraph, then `See Premium` |

- [ ] **Step 1: Write the failing tests.** A free member's hub contains `For you today` before `Your recovery toolkit`; the reflections and audio indexes contain no `🔒` and no `rf-lock`; a Premium member sees no `Preview` chips; the signed-out hub still renders.
- [ ] **Step 2: Run them and confirm they fail.**
- [ ] **Step 3: Implement.** Access rules do not change: `can_listen`, `can_read_full` and `premium_required` stay as they are. Only labels and the order of the hub change. No prices appear.
- [ ] **Step 4: Run `resources` tests and `apps.accounts.tests_nav.LibraryToolsNavTest` (pass). Check both indexes at 375px in light and dark. Commit.**

### Task 3.3: Anchor replies in place after a hard check-in

**Files:**
- Modify: `apps/accounts/views.py` (add `coach_open_from_checkin`; refactor the session-creating part of `coach_start_from_checkin` at line 5333 into a helper both use), `apps/accounts/urls.py`, `apps/accounts/templates/accounts/partials/_next_action.html`, `apps/accounts/templates/accounts/checkin_confirmation.html:22`, `apps/accounts/templates/accounts/recovery_coach.html:58-80,233-240`
- Test: `apps/accounts/test_anchor_inline.py` (create)

**Interfaces:**
- Produces:
  - `POST /accounts/recovery-coach/checkin/<int:checkin_id>/open/` named `coach_open_from_checkin`, returning `{"session_id": int, "opener": str, "send_url": str}`. Reuses the existing `checkin_support` session for that check-in when there is one.
  - The reply box posts `session_id` and `message` to the existing `accounts:coach_send_message` and appends the reply.

**Exact copy:** card heading `Anchor`; loading text `Anchor is reading your check-in…`; notice under the card `Anchor is an AI, not a counselor. In crisis, call or text 988.`; reply placeholder `Write back, if you want to`; send button `Send to Anchor`; link `Open the full conversation`.

- [ ] **Step 1: Write the failing tests**

```python
@mock.patch('apps.accounts.views.generate_checkin_opener', return_value='I saw your check-in. I am here.')
def test_open_creates_one_free_session_with_the_opener(self, _):
    url = reverse('accounts:coach_open_from_checkin', args=[self.hard.id])
    first, second = self.client.post(url).json(), self.client.post(url).json()
    self.assertEqual(first['opener'], 'I saw your check-in. I am here.')
    self.assertEqual(first['session_id'], second['session_id'])
    self.assertEqual(RecoveryCoachSession.objects.filter(trigger='checkin_support').count(), 1)

def test_api_failure_still_returns_the_static_opener(self):
    with self.settings(ANTHROPIC_API_KEY=''):
        data = self.client.post(reverse('accounts:coach_open_from_checkin', args=[self.hard.id])).json()
    self.assertIn("I'm here", data['opener'])

def test_replies_are_never_capped_for_a_free_member(self):
    session_id = self.open()['session_id']
    for _ in range(5):
        response = self.send(session_id, 'still here')        # send_coach_message mocked
        self.assertEqual(response.status_code, 200)
    self.assertFalse(FeatureEvent.objects.filter(feature='anchor_cap_hit').exists())

def test_someone_elses_checkin_is_a_404(self):
    self.assertEqual(self.other_client.post(reverse('accounts:coach_open_from_checkin', args=[self.hard.id])).status_code, 404)

def test_okay_checkin_does_not_open_a_session(self):
    self.assertEqual(self.client.post(reverse('accounts:coach_open_from_checkin', args=[self.okay.id])).status_code, 400)
```

- [ ] **Step 2: Run them and confirm they fail.**
- [ ] **Step 3: Implement.** After a hard check-in the `support` action calls the endpoint and renders the opener, the reply box and the existing free audio player. The same card renders on `checkin_confirmation.html`. On the chat page, replace the full-screen disclaimer modal on first visit with the one-line notice already shown at line 129; the full text stays behind its `Details` link. The crisis line and 988 and 911 links stay visible at all times.
- [ ] **Step 4: Run `apps.accounts.test_anchor_inline apps.accounts.test_anchor_conversion apps.accounts.test_coach_sos apps.accounts.test_coach_followup` (pass). Try a hard check-in locally with the key unset and confirm the static opener shows. Commit.**

### Task 3.4: Email the next-day note

**Files:**
- Create: `apps/accounts/templates/emails/anchor_followup.html`
- Modify: `apps/accounts/tasks.py` (`send_coach_followups`, after the session is created near line 431)
- Test: `apps/accounts/test_coach_followup.py`

**Exact copy:** subject `A note from Anchor`; body `Anchor left you a note on MyRecoveryPal.` and a button `Read it` linking to `accounts:recovery_coach` for that session; footer with the standard unsubscribe line. The email contains none of Anchor's message and nothing about the check-in.

- [ ] **Step 1: Write the failing tests.** With `send_email` mocked: a follow-up for a member with `email_notifications=True` calls it once with subject `A note from Anchor`, and neither the plain nor the HTML body contains the generated message text, `craving`, `mood` or `check-in`; a member with `email_notifications=False` gets no email; a failing `send_email` does not stop the session, notification and push from being created.
- [ ] **Step 2: Run them and confirm they fail.**
- [ ] **Step 3: Implement** with `apps.accounts.email_service.send_email` inside its own `try`.
- [ ] **Step 4: Run the test file (pass). Commit. Update the Celery Beat note for `send_coach_followups` in `CLAUDE.md`.**

---

## Measurement schedule

Run `python manage.py engagement_report` on production on each date and compare with the baselines in Part 1.

| Date | Read |
|---|---|
| 2027-01-05 | Phase 0A findings count; Phase 0B first true week-1 return number and per-feature members |
| 2027-01-12 | Phase 1 first read (direction only; too few members to decide) |
| 2027-01-19 | Phase 2: pledge-to-reading rate, lessons completed, counter-plus-other share |
| 2027-02-02 | Phase 3: Library opens, Anchor members, hard check-in replies, follow-ups answered |
| 2027-03-15 | Phase 1 decision: keep the welcome flow for everyone, or stop it with `init_welcome_test --stop` |

On every read, check the court guard: members logging attendance and paying court members must not be lower than on 2026-11-29 (4 and 1).

## Calls made in this plan that Ryan can reverse

1. Native tabs lose the Alerts tab to make room for Library; the unread badge moves to Profile.
2. The picture picker offers medallions only. Illustrations wait for artwork.
3. Recovery stage is no longer asked anywhere; the field stays on the model.
4. No reward is given for finishing the checklist. Opening days 8 to 14 of First 30 Days as a reward was considered and left out because it changes what Premium includes.
5. `:focus-visible` uses `!important` to beat the 22 page stylesheets that remove outlines.
6. The quote card ("Daily recovery thought") leaves Today and stays on the feed; Today shows the Library's daily reading instead.
7. Existing members can change their name from Edit Profile in Phase 1, in both test arms.

## Noticed, not in this plan

- `onboarding_view`, `skip_onboarding` and `accounts/onboarding.html` are unreachable from the product. Removing them is a separate cleanup.
- `User.last_seen` is updated only from the members directory page, so the admin dashboard's active-user figures that rely on it are too low.
- `ABTestingService.create_default_tests` still defines an `onboarding_flow` test with three variants that nothing assigns.
- The 187 members with an expired no-card trial and no payment suggest the trial test should be read and closed (`trial_test_report`).
- Member interviews have not happened. The 21 members who used Anchor and the one court payer are the first people to ask.

## Execution notes (2026-11-30)

Phases 0A, 0B, 1 and 2 are merged and live (PRs 248, 249, 250, 251, 252). The `welcome_flow` test was started on production on 2026-11-30. Phase 3 is built and waiting to be merged. Where the work differs from the text above:

**Phase 0**
- Task 0.1: the global `h1`/`h2`/`h3` sizes were left out. They would have shrunk headings on every page that relies on Bootstrap's defaults. The focus ring skips text fields and is white on ink and blue surfaces.
- Task 0.3: a non-public profile is still visible to members in a short form, so the owner sees "Other members see a short version of your profile", not "Only you can see this".
- Task 0.4: the compact member footer keeps the support banner and adds Guidelines, Cookies and the Dry January tracker. The 3-day streak rule also holds the founding-offer card.
- Tasks 0.7 and 0.8: a locked reading or lesson is not recorded as a view; the audio player no longer preloads; reaching the free Anchor limit is recorded when the Anchor page shows the upgrade card; the report keeps its baseline groups on written rows only and prints the counter-plus-other share both ways.

**Phase 1**
- Decision 3 is only true for members with no first or last name: feeds show a first or last name in place of the username when one is set. The copy says so.
- The welcome screen does not set `has_completed_onboarding`. Since PR 253 (2026-11-30) every new signup gets the welcome email sequence from `register_view`, in both test arms.
- "I'm starting today" fills the date field; it does not submit.
- Name rules go further than the table in Task 1.1: reserved words match as stems, with look-alike digits read as letters, and a generated-looking name can only be the member's own.
- The focus can be saved empty, which is how a member removes the court card. Edit Profile links to the picture and focus pages.
- The site chrome on the welcome screen is hidden with a `bare-page` body class, not removed from the page.
- Not done: a case-insensitive unique constraint on usernames, and links in old notifications that contain a previous username.

**Phase 2**
- Decision 6 and call 6 are superseded: the quote card stays on Today, below the path. It is rendered nowhere else.
- The band reads "Next milestone: 60 days · 15 to go", "Today is day one" on day 0, and "A fresh start" when the start date is tomorrow.
- The court log is the suggested action only for a member with a Court plan, a court profile or the court focus.
- The full check-in page shows no Premium pitch after a hard check-in.

**Phase 3** (built 2026-11-30 on branch `engagement-phase-3`)
- Task 3.1: the Library hub's Premium row for Anchor reads "More time with Anchor". A member's own profile links to Notifications, because Library took the Alerts tab.
- Task 3.2: the explainer says "the first days of each program" (tracks have 3 free days, First 30 Days has 7) and "every craving session and several calm sessions" (two calm sessions are Premium). A Premium session with no preview file is labelled "Premium"; today's reading is "Free today".
- Task 3.3: the inline card is one shared partial used by Today and the full check-in page. After a reload, Today shows the Phase 2 link card, not the thread. The chat page shows "Free, no limit" in check-in, SOS and follow-up conversations. The AI and crisis notice is pinned above the thread; the first-visit dialog no longer opens by itself.
- Task 3.3: the history sent to the API now always starts with a user turn and carries the member's message once. Before this, a conversation Anchor opened began with Anchor's own message. Not yet confirmed with a real API call.
- Task 3.4: the email uses its own small template, not the marketing base, and links to the email setting.
- Also fixed: fixed 300px grid columns that made the Library hub scroll sideways on screens under 364px.
- Fixed afterwards (branch `anchor-review-followups`): the opener gives up after 12 seconds and shows the static message; the "Open the full conversation" link waits for the opener; the follow-up email no longer depends on the push call and has its own off switch (`anchor_followup_emails`); the older "start from check-in" link opens the unlimited conversation only for a hard check-in.
- Fixed afterwards (branch `phase-3-review-remaining`): Notifications is the first button on a member's own profile and shows the unread count, and the native Profile tab is lit on the notifications page; the check-in page no longer styles the card's links as buttons; Premium members see plain "Anchor" and no "Free" chips, and both lists say "Free preview"; the trial countdown banner is hidden on the day of a hard check-in, the morning after, on Craving SOS and in a support conversation; Anchor's context uses the member's own calendar day.
