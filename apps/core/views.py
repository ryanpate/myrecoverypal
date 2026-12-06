from datetime import datetime
from functools import lru_cache

from django.conf import settings
from django.http import Http404, HttpResponse
from django.shortcuts import render, redirect
from django.template.loader import render_to_string
from apps.core.faq import faq_schema_json
from django.views.generic import TemplateView, View
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.validators import EmailValidator
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.views.decorators.clickjacking import xframe_options_exempt
from django.views.decorators.http import require_http_methods

from apps.support_services.meeting_queries import starting_soon


# Homepage medallion wheel, in order. Day stops match the milestone emails
# (apps/accounts/counter_emails.py::MILESTONE_DAYS) plus the first 24 hours;
# after a year the page relabels the year medallions from the visitor's date.
HOME_WHEEL = (
    {'days': 1, 'n': '24', 'unit': 'hours', 'img': 'silver'},
    {'days': 7, 'n': '7', 'unit': 'days', 'img': 'classic'},
    {'days': 30, 'n': '30', 'unit': 'days', 'img': 'emerald'},
    {'days': 60, 'n': '60', 'unit': 'days', 'img': 'sunrise'},
    {'days': 90, 'n': '90', 'unit': 'days', 'img': 'sapphire'},
    {'days': 180, 'n': '6', 'unit': 'months', 'img': 'rosegold'},
    {'days': 270, 'n': '9', 'unit': 'months', 'img': 'olive'},
    {'years': 1, 'n': '1', 'unit': 'year', 'img': 'artdeco'},
    {'years': 2, 'n': '2', 'unit': 'years', 'img': 'blossom'},
    {'years': 3, 'n': '3', 'unit': 'years', 'img': 'celestial'},
    {'years': 4, 'n': '4', 'unit': 'years', 'img': 'stainedglass'},
    {'years': 5, 'n': '5', 'unit': 'years', 'img': 'antique'},
)
HOME_DESIGNS = ('anchor', 'dove', 'lighthouse', 'midnight', 'mountain', 'obsidian',
                'onyx', 'parchment', 'pearl', 'phoenix', 'sunset', 'winter')


class IndexView(TemplateView):
    template_name = 'core/index.html'

    def dispatch(self, request, *args, **kwargs):
        # If user is authenticated, redirect to progress page
        if request.user.is_authenticated:
            return redirect('accounts:progress')
        # Otherwise, show the home page
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # Live prices for the Free vs Premium section, so copy never drifts
        # from Stripe (setup commands keep SubscriptionPlan rows in sync).
        from apps.accounts.payment_models import SubscriptionPlan
        plans = SubscriptionPlan.objects.filter(is_active=True, tier='premium')
        context['premium_monthly_plan'] = plans.filter(billing_period='monthly').first()
        context['premium_yearly_plan'] = plans.filter(billing_period='yearly').first()
        from apps.accounts.founding_offer import context_for
        context.update(context_for(self.request.user, context['premium_yearly_plan']))
        context['wheel'] = HOME_WHEEL
        context['designs'] = HOME_DESIGNS
        context['faqs'] = HOME_FAQS
        context['faq_schema'] = faq_schema_json(HOME_FAQS)
        return context


# Homepage FAQ. One list feeds the visible FAQ and the FAQPage markup. No
# prices here: the plan cards above show them from the plan rows, and hide
# them where prices can't be shown (stripe-only).
HOME_FAQS = [
    ('Is MyRecoveryPal a free sobriety tracker?',
     'Yes. Enter your sober date at the top of this page to count your days, see the date of your '
     'next medallion and what you&rsquo;ve kept by not spending. It works without an account; a free '
     'account saves your counter and adds a daily pledge and check-in.'),
    ('What is free and what does Premium add?',
     'Free covers the community feed and private messaging, your sobriety counter, the daily check-in '
     'and pledge, Craving SOS, free guided audio, today&rsquo;s reflection, the first week of every '
     'guided program, worksheets to fill in and print, and 3 AI coach messages a day. Premium adds '
     'every guided program, the full audio and reflection library, saved worksheets with a workbook '
     'PDF, 20 AI coach messages a day, and mood and craving trends. It starts with a 7-day free trial.'),
    ('Who is MyRecoveryPal for?',
     'People in recovery from alcohol, drugs or other addictions, people thinking about quitting, and '
     'family and friends supporting someone. It works alongside any path, including AA, NA, SMART '
     'Recovery or none.'),
    ('Is my information private?',
     'Your journal is private; only you can read it. You choose what goes on your profile and in the '
     'community feed. We don&rsquo;t sell your data and we don&rsquo;t show ads. Messages you send to '
     'the AI coach are processed by Anthropic to write the reply; the '
     '<a href="/privacy/">privacy policy</a> has the details.'),
    ('What is Anchor, the AI coach?',
     'Anchor is an AI coach you can message about cravings, triggers and hard days. Free members get '
     '3 messages a day and Premium members get 20. It isn&rsquo;t therapy and can&rsquo;t replace '
     'professional treatment. <a href="/ai-recovery-coach/">More about Anchor</a>.'),
    ('Is MyRecoveryPal a replacement for professional treatment?',
     'No. MyRecoveryPal is peer support and self-help tools, not medical treatment or therapy. Keep '
     'working with your doctor, counselor or program. If you are in crisis in the US, call or text 988.'),
]
class AboutView(TemplateView):
    template_name = 'core/about.html'

class ContactView(TemplateView):
    template_name = 'core/contact.html'

class PrivacyView(TemplateView):
    template_name = 'core/privacy.html'

class TermsView(TemplateView):
    template_name = 'core/terms.html'

class TeamView(TemplateView):
    template_name = 'core/team.html'


class GuidelinesView(TemplateView):
    template_name = 'core/guidelines.html'


class SuccessStoriesView(TemplateView):
    template_name = 'core/success_stories.html'


class CookiesView(TemplateView):
    template_name = 'core/cookies.html'


class CrisisView(TemplateView):
    template_name = 'resources/crisis.html'


class OfflineView(TemplateView):
    template_name = 'core/offline.html'


class InstallGuideView(TemplateView):
    template_name = 'core/install.html'


class GetAppView(TemplateView):
    template_name = 'core/get_app.html'


class DemoView(TemplateView):
    template_name = 'core/demo.html'


class SoberGridAlternativeView(TemplateView):
    template_name = 'core/sober_grid_alternative.html'


class AlcoholRecoveryAppView(TemplateView):
    template_name = 'core/alcohol_recovery_app.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['faqs'] = ALCOHOL_APP_FAQS
        context['faq_schema'] = faq_schema_json(ALCOHOL_APP_FAQS)
        return context


# One list feeds the visible FAQ and the FAQPage markup.
ALCOHOL_APP_FAQS = [
    ('Is there a free sobriety calculator app?',
     'Yes. MyRecoveryPal counts your days sober from your sober date and marks each milestone, free. '
     'It runs in any web browser and as an iPhone app; there is no Android app yet, but the website '
     'works on Android phones. To see your number without an account, use the '
     '<a href="/sobriety-calculator/">sobriety calculator</a>.'),
    ('How do alcohol recovery apps help with sobriety?',
     'They keep your day count in front of you, give you a small daily routine such as a pledge and a '
     'check-in, and put you in touch with other people who are staying sober. MyRecoveryPal focuses on '
     'that last part: support from other people.'),
    ('Is MyRecoveryPal free to use?',
     'It is free to join. The sobriety counter, daily pledge and check-ins, community feed, private '
     'messages, private journal, meeting finder, Craving SOS and 3 AI coach messages a day are all '
     'free. Premium ($9.99/month or $59.99/year, with a 7-day free trial) adds streak protection, mood '
     'and craving insights with a weekly recap, every guided program and 20 AI coach messages a day.'),
    ('Can I keep my recovery private?',
     'You choose your username and what goes on your profile. Your profile stays hidden from other '
     'members unless you make it public, and your journal is only ever visible to you.'),
    ('How is MyRecoveryPal different from I Am Sober or similar apps?',
     'Tracking apps focus mainly on counting sober days. MyRecoveryPal counts your days too, but it is '
     'built around people: you can follow other members, message them and ask someone to be your '
     'Recovery Pal.'),
]


class DrugAddictionRecoveryAppView(TemplateView):
    template_name = 'core/drug_addiction_recovery_app.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['faqs'] = DRUG_APP_FAQS
        context['faq_schema'] = faq_schema_json(DRUG_APP_FAQS)
        return context


# One list feeds the visible FAQ and the FAQPage markup.
DRUG_APP_FAQS = [
    ('Is there a free addiction recovery app for drugs?',
     'Yes. MyRecoveryPal is free to join. It counts your clean time, gives you a daily pledge and '
     'check-in, lists NA meetings, and connects you with other people in recovery. It runs in any web '
     'browser and as an iPhone app; there is no Android app yet, but the website works on Android phones.'),
    ('Is there an app for Narcotics Anonymous (NA)?',
     'MyRecoveryPal is not affiliated with NA, but it works alongside an NA program: track your clean '
     'time, <a href="/support/meetings/na/">find NA meetings</a>, and stay in touch with other members '
     'between meetings. The <a href="/clean-time-calculator/">clean time calculator</a> shows your next '
     'key tag without an account.'),
    ('Is MyRecoveryPal free?',
     'It is free to join. The clean time counter, daily pledge and check-ins, community feed, private '
     'messages, private journal, meeting finder, Craving SOS and 3 AI coach messages a day are all '
     'free. Premium ($9.99/month or $59.99/year, with a 7-day free trial) adds streak protection, mood '
     'and craving insights with a weekly recap, every guided program and 20 AI coach messages a day.'),
    ('Can I keep my recovery private?',
     'You choose your username and what goes on your profile. Your profile stays hidden from other '
     'members unless you make it public, and your journal is only ever visible to you.'),
    ('Does the app work for all drug addictions?',
     'Yes. It works the same whatever you are recovering from: opioids, stimulants, benzodiazepines, '
     'marijuana or anything else.'),
    ('Is MyRecoveryPal a replacement for detox or treatment?',
     'No. It is peer support and self-help tools. Stopping some drugs can be medically dangerous, so '
     'talk to a doctor before you stop. In the US, SAMHSA&rsquo;s National Helpline is free and open '
     '24 hours a day at 1-800-662-4357.'),
]


class SobrietyCounterAppView(TemplateView):
    """Redirects to sobriety calculator - consolidated for better SEO"""
    def get(self, request, *args, **kwargs):
        return redirect('core:sobriety_calculator', permanent=True)


class FreeAAAppView(TemplateView):
    """Redirects to alcohol recovery app - consolidated for better SEO"""
    def get(self, request, *args, **kwargs):
        return redirect('core:alcohol_recovery_app', permanent=True)


class OpioidRecoveryAppView(TemplateView):
    """Redirects to drug addiction recovery app - consolidated for better SEO"""
    def get(self, request, *args, **kwargs):
        return redirect('core:drug_addiction_recovery_app', permanent=True)


class GamblingAddictionAppView(TemplateView):
    """Redirects to main index - consolidated for better SEO (niche addiction type)"""
    def get(self, request, *args, **kwargs):
        return redirect('core:index', permanent=True)


class MentalHealthRecoveryAppView(TemplateView):
    """Redirects to main index - consolidated for better SEO"""
    def get(self, request, *args, **kwargs):
        return redirect('core:index', permanent=True)


# --- Embeddable calculator widget ------------------------------------------
# /embed/<calculator>/ is a small standalone page other sites show in an
# iframe; /calculator-widget/ hands out the code. See WIDGETS for the two kinds.

WIDGETS = {
    'sobriety-calculator': {
        'kind': 'sober', 'title': 'Sobriety Calculator', 'date_noun': 'sobriety date',
        'page': 'core:sobriety_calculator',
        'milestones': [[1, '24 hours'], [7, '1 week'], [30, '30 days'], [60, '60 days'],
                       [90, '90 days'], [180, '6 months'], [270, '9 months'], [365, '1 year']],
    },
    'clean-time-calculator': {
        'kind': 'clean', 'title': 'Clean Time Calculator', 'date_noun': 'clean date',
        'page': 'core:clean_time_calculator',
        'milestones': [[1, '24 hours'], [30, '30 days'], [60, '60 days'], [90, '90 days'],
                       [180, '6 months'], [270, '9 months'], [365, '1 year'], [547, '18 months']],
    },
}
WIDGET_HEIGHT = 400
SITE_ORIGIN = 'https://www.myrecoverypal.com'

# The embed runs on other people's pages, so it loads nothing: no analytics,
# no fonts, no cookies. Only its own inline style and script are allowed, and
# any site may frame it (the rest of the site refuses to be framed).
EMBED_CSP = ("default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
             "base-uri 'none'; form-action 'none'; frame-ancestors *")


def widget_embed_code(slug):
    """The HTML a site owner pastes: the iframe plus a visible credit line.
    The credit is ordinary page text on their site, so it is theirs to keep or drop."""
    widget = WIDGETS[slug]
    page = SITE_ORIGIN + reverse(widget['page'])
    return (
        f'<iframe src="{SITE_ORIGIN}{reverse("core:embed_calculator", args=[slug])}" '
        f'title="{widget["title"]}" width="100%" height="{WIDGET_HEIGHT}" '
        f'style="border:0;max-width:480px;display:block;" loading="lazy"></iframe>\n'
        f'<p style="font-size:13px;margin:6px 0 0;">{widget["title"]} by '
        f'<a href="{page}">MyRecoveryPal</a></p>'
    )


@xframe_options_exempt
def embed_calculator(request, slug):
    widget = WIDGETS.get(slug)
    if not widget:
        raise Http404
    # Rendered without the request: no context processors, so no session or
    # cookie is touched and every visitor gets the same cacheable page.
    html = render_to_string('core/embed_calculator.html', {
        **widget, 'page_url': SITE_ORIGIN + reverse(widget['page']),
    })
    response = HttpResponse(html)
    # ContentSecurityPolicyMiddleware keeps a header that is already set.
    response['Content-Security-Policy-Report-Only' if settings.CSP_REPORT_ONLY
             else 'Content-Security-Policy'] = EMBED_CSP
    response['X-Robots-Tag'] = 'noindex'
    return response


class CalculatorWidgetView(TemplateView):
    """"Sobriety calculator widget for your website": preview and copy-paste code."""
    template_name = 'core/calculator_widget.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['widgets'] = [
            {'slug': slug, 'title': w['title'], 'code': widget_embed_code(slug),
             'embed_url': reverse('core:embed_calculator', args=[slug])}
            for slug, w in WIDGETS.items()
        ]
        context['height'] = WIDGET_HEIGHT
        return context


class DryJanuaryBannerMixin:
    """Adds the seasonal Dry January banner to a page (December and January)."""

    def get_context_data(self, **kwargs):
        from django.utils import timezone
        from apps.accounts.dry_january import banner
        context = super().get_context_data(**kwargs)
        context['dry_january_banner'] = banner(timezone.localdate())
        return context


class SobrietyCalculatorView(DryJanuaryBannerMixin, TemplateView):
    template_name = 'core/sobriety_calculator.html'


class CleanTimeCalculatorView(DryJanuaryBannerMixin, TemplateView):
    """SEO landing page targeting NA / drug-recovery "clean time calculator"
    queries. The head term "sobriety calculator" is locked up by high-authority
    AA/treatment sites; "clean time calculator" is owned only by low-authority
    regional NA chapter pages, so this is a realistic top-3 opportunity.

    Shares the calculator widget with the sobriety calculator but is framed in
    NA language (clean date, key tags, drug recovery) with a substance-neutral
    recovery timeline — distinct enough to avoid duplicate-content overlap."""
    template_name = 'core/clean_time_calculator.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['faqs'] = CLEAN_TIME_FAQS
        context['faq_schema'] = faq_schema_json(CLEAN_TIME_FAQS)
        return context


# One list feeds the visible FAQ and the FAQPage markup. Questions are plain
# text (no HTML entities); answers may hold links.
CLEAN_TIME_FAQS = [
    ('What is clean time?',
     "Clean time is the continuous length of time you've gone without using drugs or alcohol. In Narcotics Anonymous it's counted from your clean date, usually the day after you last used, and members celebrate milestones with key tags at meetings."),
    ('What are the NA key tag colors and milestones?',
     'White (welcome, or the desire to stop), orange (30 days), green (60 days), red (90 days), blue (6 months), yellow (9 months), glow-in-the-dark (1 year), gray (18 months) and black (multiple years). Each is given out at a meeting to mark that milestone.'),
    ('Do I reset my clean time after a relapse?',
     "In NA, clean time is continuous, so most members reset their clean date after a relapse and start counting again. A relapse doesn't erase the recovery skills you've built or the healing your body has done. Many people with long-term recovery relapsed along the way."),
    ("What's the difference between clean time and sober time?",
     'They measure the same thing: continuous time in recovery. Clean time is NA\'s term, for time off all drugs; sobriety is more common in AA, for time off alcohol. If you prefer the AA framing, the <a href="/sobriety-calculator/">sobriety calculator</a> does the same count.'),
    ('Does this calculator work for any program?',
     'Yes. Clean time is NA language, but it works for any path: NA, AA, Cocaine Anonymous, SMART Recovery or recovery on your own. Enter the day you stopped using.'),
    ('Is there a clean time calculator app?',
     'Yes. MyRecoveryPal has a free iPhone app that keeps your clean time counting, with a daily check-in and milestone reminders. There is no Android app yet, but this page and the rest of the site work in any phone browser. <a href="/get-app/">Get the iPhone app</a>.'),
    ('Is this clean time calculator free and private?',
     "Yes. It's free with no signup, and your clean date stays in your browser unless you choose to send it: it only goes to our servers if you ask for milestone emails or create a free MyRecoveryPal account to save it."),
]


class OnlineAAMeetingsView(TemplateView):
    """SEO landing page targeting "online AA meetings" queries.

    Renders live directory data (counts + today's meetings) so the page
    stays fresh without manual maintenance; the weekly sync task keeps the
    underlying meetings current."""
    template_name = 'core/online_aa_meetings.html'

    def get_context_data(self, **kwargs):
        from apps.support_services.models import Meeting
        context = super().get_context_data(**kwargs)
        online = Meeting.objects.filter(
            is_active=True, is_approved=True, attendance_option='online',
        ).exclude(program='NA')  # this page is about AA; NA has /support/meetings/na/
        # Python weekday: 0=Monday; Meeting model: 0=Sunday.
        today_meeting_day = (datetime.now().weekday() + 1) % 7
        context['online_count'] = online.count()
        context['todays_meetings'] = list(
            online.filter(day=today_meeting_day).order_by('time')[:12])
        context['today_name'] = dict(Meeting.DAY_CHOICES).get(
            today_meeting_day, '')
        return context


class CravingSOSView(TemplateView):
    """Craving SOS — the "2 AM toolbox".

    Public: breathing / urge surfing / grounding tools, crisis line, and
    online meetings starting soon. Logged-in members additionally get a
    one-tap never-rate-limited Anchor session and their pledge reason."""
    template_name = 'core/craving_sos.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['soon_meetings'] = starting_soon(hours=3, limit=6)
        from apps.accounts.events import record
        record(self.request.user, 'sos_view')
        from resources.audio_views import active_tracks
        context['sos_audio'] = list(active_tracks().filter(
            is_free=True, category__in=('cravings', 'calm')))
        if self.request.user.is_authenticated:
            from apps.accounts.plan_models import RelapsePreventionPlan
            plan = RelapsePreventionPlan.objects.filter(
                user=self.request.user).first()
            context['has_plan'] = bool(plan and plan.filled_section_count)
        return context


class RelapsePreventionPlanLandingView(TemplateView):
    """SEO landing page targeting "relapse prevention plan" queries.

    Static content (worksheet preview + FAQ); the interactive builder
    lives behind login at accounts:relapse_plan."""
    template_name = 'core/relapse_prevention_plan.html'


class SobrietyMedallionMakerView(TemplateView):
    """SEO landing page for the milestone badge creator.

    Targets: "sobriety medallion", "AA chip generator", "recovery badge maker".
    Dedicated SEO content lives here; the interactive creator is at
    /accounts/milestone-badge/.
    """
    template_name = 'core/sobriety_medallion_maker.html'

    def get_context_data(self, **kwargs):
        from apps.accounts.keepsakes import keepsake_price_cents
        from apps.accounts.medallion_pack import PACK_PRICE_CENTS
        from apps.accounts.milestone_image import BADGE_STYLES
        context = super().get_context_data(**kwargs)
        context['badge_styles'] = BADGE_STYLES
        context['pack_price'] = PACK_PRICE_CENTS / 100
        context['mug_price'] = keepsake_price_cents('mug', self.request.user) / 100
        context['sticker_price'] = keepsake_price_cents('sticker', self.request.user) / 100
        context['faqs'] = MEDALLION_FAQS
        context['faq_schema'] = faq_schema_json(MEDALLION_FAQS)
        return context


# One list feeds the visible FAQ and the FAQPage markup. Style counts match
# milestone_image.BADGE_STYLES (24) and FREE_BADGE_STYLES (3); a test checks.
MEDALLION_FAQS = [
    ('What is a sobriety medallion?',
     'A sobriety medallion (also called an AA chip, recovery coin or sober token) marks a specific '
     'amount of clean time. Many AA groups hand them out at milestones such as 24 hours, 30, 60 and 90 '
     'days, 6 months, 9 months and each year after. This maker creates a digital version to keep or share.'),
    ('Can I get a virtual sobriety chip?',
     'Yes. That is what this makes: a virtual AA-style chip with your clean time on it, as an image '
     'you can download, set as your lockscreen or share. It is not an official AA or NA item.'),
    ('Is this medallion maker really free?',
     'Yes. Three styles (Classic, Silver and Mountain) are free to make and download with no account. '
     'A free MyRecoveryPal account unlocks all 24 styles and fills in your day count from your '
     'sobriety date.'),
    ('Do I need to sign up to use the medallion maker?',
     'No. You can make and download a medallion in three of the styles without signing up. Signing up '
     'is free and unlocks the other 21.'),
    ('Why do year medallions use Roman numerals?',
     'Many physical AA medallions stamp the year count in Roman numerals (V for 5, X for 10, XXV for '
     '25). Our digital medallions follow the same convention: year badges show the Roman numeral, '
     'while month and day badges show the number with the unit underneath.'),
    ('Can I share my medallion on Instagram, TikTok, or Facebook?',
     'Yes. After making your medallion, tap Share to open your device&rsquo;s share sheet or copy a '
     'link. You can also download the PNG and upload it to any platform.'),
    ('What’s the difference between a medallion, chip, and sober coin?',
     'They are different names for the same thing: a token marking continuous clean time. AA groups '
     'usually say medallions or chips, and NA uses key tags. A digital medallion works whichever '
     'program you follow, or none.'),
    ('Can I customize my medallion with my name?',
     'Yes. Add your name or initials and a short message of up to 40 characters (like &ldquo;One day '
     'at a time&rdquo;), pick a style, choose a text color (white, gold, silver, black, cream, bronze '
     'or your own), turn the outline on or off, and show your time in days, months or years.'),
    ('What format does my medallion download in?',
     'The free download is a 1080×1080 PNG with a small myrecoverypal.com stamp, sized for Instagram '
     'posts, profile pictures and lockscreens.<span class="stripe-only"> The optional HD Medallion '
     'Pack adds a 2048×2048 print-quality version with no stamp, a story and phone-wallpaper size, '
     'and an animated video for Reels and TikTok.</span>'),
]


class AIRecoveryCoachView(TemplateView):
    template_name = 'core/ai_recovery_coach.html'


class CourtOrderedMeetingTrackerView(TemplateView):
    template_name = 'core/court_ordered_meeting_tracker.html'

    def get_context_data(self, **kwargs):
        from apps.accounts.payment_models import SubscriptionPlan
        context = super().get_context_data(**kwargs)
        context['court_monthly_plan'] = SubscriptionPlan.objects.filter(
            tier='court', billing_period='monthly', is_active=True).first()
        context['court_yearly_plan'] = SubscriptionPlan.objects.filter(
            tier='court', billing_period='yearly', is_active=True).first()
        from apps.accounts.court_purchase import SINGLE_REPORT_PRICE_CENTS
        context['single_report_price'] = SINGLE_REPORT_PRICE_CENTS / 100
        context['faqs'] = COURT_TRACKER_FAQS
        context['faq_schema'] = faq_schema_json(COURT_TRACKER_FAQS)
        return context


# One list feeds the visible FAQ and the FAQPage markup. Questions are plain
# text (no HTML entities); answers may hold entities and links.
COURT_TRACKER_FAQS = [
    ('How does the court verify AA meeting attendance?',
     "Courts traditionally verify AA or NA attendance with a paper card signed by the meeting chair, which your probation officer reviews at check-ins. Some courts and POs also accept digital attendance logs. MyRecoveryPal generates a PDF attendance report with a tamper-evident SHA-256 fingerprint and a public verification link, so your probation officer can confirm the report hasn't been altered &mdash; something a paper card can't offer. Always confirm with your PO which formats your court accepts."),
    ('Does this work for DUI classes and drug court programs?',
     'Yes. The report covers any date range, so it works for a 90-day DUI meeting requirement, a multi-year drug court program, or family court orders. Note that DUI <em>education classes</em> (state-certified programs) issue their own completion certificates &mdash; MyRecoveryPal documents the recovery-meeting attendance portion of your requirements (AA, NA, SMART, and other programs).'),
    ('Will my court accept a PDF report instead of a signed paper card?',
     'Some courts and probation officers accept digital documentation, but not all, and some issue their own form. Check your court order or ask your probation officer before you rely on it. The tamper-evident fingerprint and verification URL let a probation officer confirm the report has not been altered. Self-reported entries are clearly flagged in the report.'),
    ('What if my court requires meeting chair signatures?',
     'At the meeting, you show a one-time QR code and the chair or secretary confirms it on their own phone; at an online meeting you paste a confirmation link in the chat instead. Either works from an hour before the meeting until six hours after it starts. The report marks that meeting &ldquo;Chair-confirmed&rdquo; with their name and the time; everything else is labeled &ldquo;Self-reported&rdquo;. You can&rsquo;t confirm your own attendance, and editing an entry afterwards removes its confirmation. If your court specifically requires an ink signature, keep a paper card alongside this and use MyRecoveryPal for the cumulative, verifiable report.'),
    ('Can I use this for SMART Recovery or other secular programs?',
     'Yes. MyRecoveryPal tracks AA, NA, CA, MA, GA, SMART Recovery, Refuge Recovery, LifeRing, and other recovery programs equally. Which programs count toward your requirement is up to your court, so check your order or ask your probation officer.'),
    ('Is this a substitute for actually attending meetings?',
     'No. This is a record-keeping tool, and self-reported entries are clearly flagged. Give your court an honest record.'),
    ('How is my information protected?',
     "Your case number and probation officer's email are visible only to you and (when you choose) the people you email reports to. The public verify page intentionally does not show your name, case number, or any personal information &mdash; only the report&rsquo;s period, meeting count, the date it was generated and its fingerprint."),
]


class ForProbationOfficersView(TemplateView):
    """Print-friendly verification guide for POs / drug-court coordinators.
    Doubles as the outreach one-pager linked in emails to referral sources."""
    template_name = 'core/for_probation_officers.html'


class CourtAttendanceSheetView(TemplateView):
    """SEO landing page for "AA meeting attendance sheet" / "court ordered
    attendance sheet" searches: a free printable sheet that leads into the
    digital Court Compliance tracker."""
    template_name = 'core/court_attendance_sheet.html'

    def get_context_data(self, **kwargs):
        from apps.accounts.court_purchase import SINGLE_REPORT_PRICE_CENTS
        from apps.accounts.payment_models import SubscriptionPlan
        context = super().get_context_data(**kwargs)
        context['single_report_price'] = SINGLE_REPORT_PRICE_CENTS / 100
        context['court_monthly_plan'] = SubscriptionPlan.objects.filter(
            tier='court', billing_period='monthly', is_active=True).first()
        context['sheet_rows'] = ATTENDANCE_SHEET_ROWS
        # One list feeds both the visible FAQ and the FAQPage markup, so they
        # can't drift apart. Answers may hold links; the schema gets plain text.
        context['faqs'] = ATTENDANCE_SHEET_FAQS
        context['faq_schema'] = faq_schema_json(ATTENDANCE_SHEET_FAQS)
        return context


ATTENDANCE_SHEET_ROWS = 15

ATTENDANCE_SHEET_FAQS = [
    ('Who signs an AA meeting attendance sheet?',
     'Usually the meeting chair or secretary. Arrive a few minutes early or stay after the meeting '
     'and ask them to print their name, sign, and add a group phone number or contact. Some groups '
     'use a stamp or initials instead; your probation officer decides what they accept. Each AA group '
     'decides for itself whether to sign court slips, so ask before the meeting starts.'),
    ('Is this the same as an AA court card or court slip?',
     'Yes. Court card, court slip, AA slip, sign-in sheet and attendance sheet are different names '
     'for the same thing: a paper record of the meetings you attended, signed by someone at each one. '
     'If your court handed you its own card, use that; this sheet is for when it didn&rsquo;t.'),
    ('Will my court accept this attendance sheet?',
     'Some courts and probation officers accept any sheet that shows the date, meeting, location and '
     'a chair&rsquo;s signature; others issue their own form. Check your court order or ask your '
     'probation officer before you rely on it. If your court gave you a form, use theirs.'),
    ('Can I use it for NA, SMART Recovery or other meetings?',
     'Yes. The sheet isn&rsquo;t AA-only: write the meeting name and type in each row, whether it&rsquo;s '
     'AA, NA, CA, SMART Recovery, Celebrate Recovery or another group. Whether non-12-step meetings '
     'count toward your requirement is up to your court order, so check it first.'),
    ('How many meetings fit on one sheet?',
     'Fifteen, one per row. It prints on one letter-size page in landscape. Print as many copies as '
     'you need and number them, so a run of 90 meetings is six sheets.'),
    ('How do I get an attendance sheet signed at an online meeting?',
     'There is no one to hand a paper sheet to on Zoom. Message the host in the meeting chat after '
     'the meeting and ask them to confirm your attendance, or log the meeting in MyRecoveryPal and '
     'paste its confirmation link in the chat so the host can confirm it on their own device. '
     '<a href="/online-meetings-proof-of-attendance/">More on proof of attendance for online meetings</a>.'),
    ('What if I lose my attendance sheet?',
     'A lost paper sheet usually means those meetings can&rsquo;t be proven. Take a photo of the sheet '
     'after every meeting, or log meetings in MyRecoveryPal so the record is saved to your account.'),
]


def court_attendance_sheet_pdf(request):
    """The blank printable sheet. Same bytes for everyone, so render once per process."""
    pdf = _attendance_sheet_pdf_bytes()
    response = HttpResponse(pdf, content_type='application/pdf')
    response['Content-Disposition'] = 'inline; filename="meeting-attendance-sheet.pdf"'
    response['Cache-Control'] = 'public, max-age=86400'
    return response


@lru_cache(maxsize=1)
def _attendance_sheet_pdf_bytes():
    from io import BytesIO
    from weasyprint import HTML
    html = render_to_string('core/court_attendance_sheet_pdf.html',
                            {'rows': range(ATTENDANCE_SHEET_ROWS)})
    buf = BytesIO()
    HTML(string=html).write_pdf(target=buf)
    return buf.getvalue()


class ProbationProofGuideView(TemplateView):
    """SEO/AI-answer page for "how to prove AA attendance to probation officer":
    the attendee's options, and a sourced comparison of court-proof apps."""
    template_name = 'core/probation_proof_guide.html'

    def get_context_data(self, **kwargs):
        from apps.accounts.court_purchase import SINGLE_REPORT_PRICE_CENTS
        from apps.accounts.payment_models import SubscriptionPlan
        context = super().get_context_data(**kwargs)
        context['single_report_price'] = SINGLE_REPORT_PRICE_CENTS / 100
        context['court_monthly_plan'] = SubscriptionPlan.objects.filter(
            tier='court', billing_period='monthly', is_active=True).first()
        context['faqs'] = PROBATION_PROOF_FAQS
        context['faq_schema'] = faq_schema_json(PROBATION_PROOF_FAQS)
        return context


PROBATION_PROOF_FAQS = [
    ('How do I prove AA meeting attendance to my probation officer?',
     'Ask your probation officer what proof they accept first. The usual options are a paper court '
     'card signed by the meeting chair, a written confirmation from an online meeting&rsquo;s host, or '
     'an app that records each meeting and produces a report. Whatever you use, the record should list '
     'each meeting&rsquo;s name, date, time and place, and show who confirmed it.'),
    ('Will my probation officer accept an app instead of a signed court card?',
     'Some probation officers accept digital records and some don&rsquo;t, and some courts issue their '
     'own form that must be signed. Show your officer a sample report before you rely on any app, and '
     'keep a paper card as backup if they are unsure.'),
    ('What is the best app for court-ordered meeting attendance?',
     'It depends on what your court asks for. My Meeting Card uses GPS check-in, 12 Step Online '
     'verifies its own online meetings against chat logs, Cope Compass focuses on gambling recovery, '
     'MeetingMaker records check-in and check-out times, and MyRecoveryPal logs in-person and online '
     'meetings of any program for free, lets the chair or host confirm each one, and produces a PDF '
     'report with a fingerprint the officer can verify online.'),
    ('Can my probation officer tell if an attendance report was altered?',
     'Only if the report is built for it. A MyRecoveryPal report prints a verification link: '
     'myrecoverypal.com/verify/court/ followed by the first characters of the report&rsquo;s SHA-256 '
     'fingerprint. Opening it shows the report&rsquo;s period, meeting count and full fingerprint, and '
     'any edit to the PDF changes the fingerprint. Cope Compass signs its records, and 12 Step Online '
     'will confirm a document on request from a legal official. A plain screenshot or spreadsheet '
     'offers no such check.'),
    ('Does an AA group have to sign my court card?',
     'No. Each AA group decides for itself whether to sign court slips. Ask the chair or secretary '
     'before the meeting starts. If a group won&rsquo;t sign, an app confirmation from the chair, or a '
     'different meeting, are the usual alternatives.'),
    ('Do online meetings count for court-ordered attendance?',
     'Some courts accept online meetings, some require in-person attendance, and some cap how many can '
     'be online. Check your court order or ask your probation officer. '
     '<a href="/online-meetings-proof-of-attendance/">How to get proof at online meetings</a>.'),
]


class OnlineMeetingProofView(TemplateView):
    """SEO landing page for "proof of attendance online AA meetings": court-ordered
    members attending on Zoom have no chair to sign a paper card."""
    template_name = 'core/online_meeting_proof_of_attendance.html'

    def get_context_data(self, **kwargs):
        from apps.accounts.court_purchase import SINGLE_REPORT_PRICE_CENTS
        from apps.accounts.payment_models import SubscriptionPlan
        from apps.support_services.models import Meeting
        context = super().get_context_data(**kwargs)
        # The page says "online AA meetings", so count them the way the
        # online AA page does (NA has its own directory).
        context['online_count'] = Meeting.objects.filter(
            is_active=True, is_approved=True, attendance_option='online',
        ).exclude(program='NA').count()
        context['single_report_price'] = SINGLE_REPORT_PRICE_CENTS / 100
        context['court_monthly_plan'] = SubscriptionPlan.objects.filter(
            tier='court', billing_period='monthly', is_active=True).first()
        context['faqs'] = ONLINE_PROOF_FAQS
        context['faq_schema'] = faq_schema_json(ONLINE_PROOF_FAQS)
        return context


ONLINE_PROOF_FAQS = [
    ('Do online AA meetings count for court-ordered attendance?',
     'Some courts and probation officers accept online meetings, some don&rsquo;t, and some limit how '
     'many of your required meetings can be online. Check your court order or ask your probation '
     'officer before you rely on online meetings.'),
    ('How do I get proof of attendance at a Zoom AA meeting?',
     'After the meeting, message the host or secretary in the chat and ask them to confirm your '
     'attendance. Some online groups have a secretary who emails attendance confirmations; check the '
     'group&rsquo;s website. You can also log the meeting in MyRecoveryPal and paste its confirmation '
     'link in the chat, so the host confirms it on their own device and the meeting is marked '
     'chair-confirmed on your report. The link works from an hour before the meeting until six hours '
     'after it starts.'),
    ('Are online AA meetings with proof of attendance free?',
     'AA meetings themselves are free; groups pass a virtual basket, but giving is optional. Asking '
     'the host to confirm is free, and so is logging meetings and getting them confirmed in '
     'MyRecoveryPal. You only pay if you want a verified PDF report for your probation officer.'),
    ('Are there court-approved online AA meetings or classes?',
     'AA does not approve or certify meetings for courts, and its meetings are not classes. Your court '
     'or probation officer decides which meetings count, so ask them whether online meetings do. DUI '
     'school and other court-ordered education classes are separate programs with their own '
     'certificates; a meeting log does not replace them.'),
    ('Does this work for online NA meetings?',
     'Yes. Log an online NA meeting the same way and paste the confirmation link in the meeting chat. '
     'Whether NA meetings count toward your requirement is up to your court order. '
     '<a href="/support/meetings/na/">Find NA meetings</a>.'),
    ('Is a screenshot of the Zoom participant list enough proof?',
     'A screenshot showing your name, the meeting and the time is useful backup, but it is easy to '
     'fake, so some probation officers want a confirmation from the host as well. Never share '
     'screenshots of other participants&rsquo; faces or full names: anonymity is a core tradition of '
     'these meetings.'),
    ('Do I need my camera on?',
     'Some courts and some hosts expect your camera on for the whole meeting before they will confirm '
     'attendance. If yours does, keep your camera on and use your real first name as your display name.'),
]


class ForRecoveryProgramsView(TemplateView):
    """One-pager for sober-living homes, DUI programs and aftercare: the people
    who refer members with a meeting requirement. Doubles as outreach collateral."""
    template_name = 'core/for_recovery_programs.html'

    def get_context_data(self, **kwargs):
        from apps.accounts.court_purchase import SINGLE_REPORT_PRICE_CENTS
        context = super().get_context_data(**kwargs)
        context['single_report_price'] = SINGLE_REPORT_PRICE_CENTS / 100
        return context


class DryJanuaryView(TemplateView):
    """SEO landing page for Dry January: a free 31-day tracker on the progress
    home (apps/accounts/dry_january.py)."""
    template_name = 'core/dry_january.html'

    def get_context_data(self, **kwargs):
        from datetime import date
        from django.utils import timezone
        from apps.accounts.dry_january import signup_year
        context = super().get_context_data(**kwargs)
        today = timezone.localdate()
        year = signup_year(today)
        context['year'] = year
        context['in_january'] = today.month == 1
        context['days_until'] = (date(year, 1, 1) - today).days
        user = self.request.user
        context['joined'] = user.is_authenticated and user.dry_january_entries.filter(year=year).exists()
        return context


class SupportLovedOneView(TemplateView):
    """SEO landing page for the Supporter feature — family/friends following a
    loved one's recovery with consent. Funnels to the Supporter tier."""
    template_name = 'core/support_a_loved_one.html'


# Sitemap View - serves static sitemap.xml
def sitemap_view(request):
    """
    Serve the static sitemap.xml file.
    This is a fallback in case Django's sitemap framework has issues.
    """
    import os
    from django.conf import settings
    from django.http import HttpResponse

    # Try to find sitemap.xml in multiple locations
    sitemap_paths = [
        os.path.join(settings.BASE_DIR, 'sitemap.xml'),
        os.path.join(settings.STATIC_ROOT, 'sitemap.xml') if hasattr(settings, 'STATIC_ROOT') and settings.STATIC_ROOT else None,
        os.path.join(settings.BASE_DIR, 'staticfiles', 'sitemap.xml'),
    ]

    sitemap_content = None
    for path in sitemap_paths:
        if path and os.path.exists(path):
            try:
                with open(path, 'r', encoding='utf-8') as f:
                    sitemap_content = f.read()
                break
            except Exception:
                continue

    if sitemap_content:
        return HttpResponse(sitemap_content, content_type='application/xml')

    # If no static file found, return a minimal sitemap
    minimal_sitemap = '''<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url>
    <loc>https://www.myrecoverypal.com/</loc>
    <changefreq>daily</changefreq>
    <priority>1.0</priority>
  </url>
  <url>
    <loc>https://www.myrecoverypal.com/blog/</loc>
    <changefreq>daily</changefreq>
    <priority>0.9</priority>
  </url>
  <url>
    <loc>https://www.myrecoverypal.com/about/</loc>
    <changefreq>monthly</changefreq>
    <priority>0.8</priority>
  </url>
  <url>
    <loc>https://www.myrecoverypal.com/contact/</loc>
    <changefreq>monthly</changefreq>
    <priority>0.7</priority>
  </url>
</urlset>'''

    return HttpResponse(minimal_sitemap, content_type='application/xml')


# Ads.txt View - serves static ads.txt for Google AdSense
def ads_txt_view(request):
    """
    Serve the ads.txt file for Google AdSense verification.
    """
    from django.http import HttpResponse

    # Hardcoded ads.txt content for reliability
    # This ensures Google AdSense can always verify the file
    ads_content = "google.com, pub-5523870768931777, DIRECT, f08c47fec0942fa0"

    return HttpResponse(ads_content, content_type='text/plain')


# Robots.txt View - serves static robots.txt
def robots_txt_view(request):
    """
    Serve the robots.txt file.
    """
    import os
    from django.conf import settings
    from django.http import HttpResponse

    # Try to find robots.txt in multiple locations
    robots_paths = [
        os.path.join(settings.BASE_DIR, 'root_files', 'robots.txt'),
        os.path.join(settings.BASE_DIR, 'robots.txt'),
        os.path.join(settings.STATIC_ROOT, 'robots.txt') if hasattr(settings, 'STATIC_ROOT') and settings.STATIC_ROOT else None,
    ]

    robots_content = None
    for path in robots_paths:
        if path and os.path.exists(path):
            try:
                with open(path, 'r', encoding='utf-8') as f:
                    robots_content = f.read()
                break
            except Exception:
                continue

    if robots_content:
        return HttpResponse(robots_content, content_type='text/plain')

    # If no file found, return a minimal robots.txt
    minimal_robots = '''User-agent: *
Allow: /
Disallow: /admin/
Disallow: /accounts/dashboard/
Disallow: /journal/

Sitemap: https://www.myrecoverypal.com/sitemap.xml
'''

    return HttpResponse(minimal_robots, content_type='text/plain')


# Custom Error Handlers
def custom_404(request, exception):
    """Custom 404 error page — logs the missing URL for debugging"""
    import logging
    logger = logging.getLogger('django.request')
    logger.warning('404 Not Found: %s (Referer: %s, UA: %s)',
                   request.get_full_path(),
                   request.META.get('HTTP_REFERER', 'none'),
                   request.META.get('HTTP_USER_AGENT', 'none')[:100])
    return render(request, '404.html', status=404)


def custom_500(request):
    """Custom 500 error page"""
    return render(request, '500.html', status=500)


def custom_403(request, exception):
    """Custom 403 error page"""
    return render(request, '403.html', status=403)


def custom_400(request, exception):
    """Custom 400 error page"""
    return render(request, '400.html', status=400)


class JournalBonusView(View):
    """
    Public landing page for the journal QR funnel.
    GET: render the page.
    POST: capture email, store promo + email in session, redirect to
          register or login depending on whether email is registered.
    """
    template_name = 'core/journal_bonus.html'
    default_promo_code = 'PAL90'

    def get(self, request):
        code = request.GET.get('code') or self.default_promo_code
        return render(request, self.template_name, {
            'promo_code': code,
        })

    def post(self, request):
        from django.contrib.auth import get_user_model
        from urllib.parse import urlencode
        User = get_user_model()

        code = (request.POST.get('code') or self.default_promo_code).strip()
        email = (request.POST.get('email') or '').strip().lower()

        # Validate email
        validator = EmailValidator()
        try:
            validator(email)
        except ValidationError:
            return render(request, self.template_name, {
                'promo_code': code,
                'submitted_email': email,
                'form_error': 'Please enter a valid email address.',
            })

        # Stash promo in session for the downstream auth flow
        request.session['journal_promo'] = code

        # Branch on whether the email is already registered
        existing = User.objects.filter(email__iexact=email).first()
        if existing is None:
            register_url = reverse('accounts:register')
            qs = urlencode({'email': email})
            return redirect(f'{register_url}?{qs}')

        # Existing user — send them through login then to claim
        claim_url = reverse('core:journal_bonus_claim')
        login_url = reverse('accounts:login')
        next_qs = urlencode({'code': code})
        next_url = f'{claim_url}?{next_qs}'
        login_qs = urlencode({'next': next_url})
        return redirect(f'{login_url}?{login_qs}')


class FaithJournalView(JournalBonusView):
    """
    Christian Recovery Journal QR funnel. Same flow as JournalBonusView,
    different default promo code and template.
    """
    template_name = 'core/faith_journal.html'
    default_promo_code = 'CHRISTIAN60'


class LovedOneView(JournalBonusView):
    """
    Loved One's Recovery Journal QR funnel. Same flow as JournalBonusView,
    different default promo code and template. Audience: family/friends
    supporting someone in recovery.
    """
    template_name = 'core/loved_one.html'
    default_promo_code = 'LOVEDONE60'


@login_required
def journal_bonus_claim(request):
    """
    Login-required handler that consumes the session promo (or ?code=
    fallback) and applies it to the now-authenticated user. Used when
    an existing user comes back through the journal funnel.
    """
    from apps.accounts.promo_service import apply_promo_to_user

    code = request.session.pop('journal_promo', None) or request.GET.get('code')
    if code:
        applied, msg = apply_promo_to_user(request.user, code)
        if applied:
            messages.success(
                request,
                "Welcome back! 60 days of Premium has been added to your account."
            )
        elif msg == 'already premium':
            messages.info(
                request,
                "You already have Premium — thanks for picking up the journal!"
            )
        elif msg == 'already redeemed':
            messages.info(request, "You've already used this code.")
        # 'invalid code' → silent, no toast

    return redirect('accounts:social_feed')
