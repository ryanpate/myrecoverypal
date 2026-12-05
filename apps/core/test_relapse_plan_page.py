"""Relapse prevention plan page (optimize-existing-page, 2026-12-05).

Targets "relapse prevention plan template". Claims must match the builder:
the plan is free, the PDF export is Premium, the builder has 7 sections.
"""
import html as htmllib
import json
import re

from django.test import TestCase, override_settings
from django.urls import reverse

from apps.accounts.plan_models import RelapsePreventionPlan


@override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
class RelapsePlanPageTests(TestCase):
    def setUp(self):
        self.html = self.client.get(reverse('core:relapse_prevention_plan')).content.decode()

    def test_title_and_h1_carry_the_term(self):
        title = re.search(r'<title>(.*?)</title>', self.html, re.S).group(1)
        self.assertIn('Relapse Prevention Plan Template', title)
        h1 = re.search(r'<h1[^>]*>(.*?)</h1>', self.html, re.S).group(1)
        self.assertIn('Relapse Prevention Plan Template', h1)

    def test_template_has_every_builder_section(self):
        # One card per text section plus contacts = 7, as in the builder.
        self.assertEqual(len(RelapsePreventionPlan.SECTION_FIELDS) + 1, 7)
        for n in range(1, 8):
            self.assertIn(f'<h3>{n}. ', self.html)
        self.assertIn('Relapse prevention plan example', self.html)

    def test_pdf_is_described_as_premium_not_free(self):
        self.assertNotIn('printable as a PDF', self.html)
        self.assertNotIn('printable PDF', self.html)
        self.assertIn('Premium members can also export it as a print-ready PDF', self.html)

    def test_no_unbacked_effect_claims(self):
        for claim in ('most-studied', 'far better', '10 minutes'):
            with self.subTest(claim=claim):
                self.assertNotIn(claim, self.html)

    def test_faq_schema_matches_visible_faq(self):
        blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', self.html, re.S)
        faq_schema = next(json.loads(b) for b in blocks if '"FAQPage"' in b)
        schema = [(q['name'], q['acceptedAnswer']['text']) for q in faq_schema['mainEntity']]
        faq = self.html.split('Relapse prevention plan FAQ</h2>')[1]
        visible = [(htmllib.unescape(q), htmllib.unescape(re.sub(r'<[^>]+>', '', a)))
                   for q, a in re.findall(r'<h3>(.*?)</h3>\s*<p>(.*?)</p>', faq, re.S)]
        self.assertEqual(len(schema), 7)
        self.assertEqual(schema, visible)

    def test_links_kept_and_added(self):
        for slug in ('trigger-identification-worksheet', 'coping-skills-for-cravings'):
            self.assertIn(reverse('resources:detail', kwargs={'slug': slug}), self.html)
        self.assertIn(reverse('core:craving_sos'), self.html)


class RelapseGuideDoesNotCompeteTests(TestCase):
    """The resource guide at /resources/resource/relapse-prevention-plan/ was
    also titled "Relapse Prevention Plan Template", so two pages chased one
    search. The guide is the how-to; the landing page owns "template"."""

    def test_guide_title_is_the_how_to(self):
        from django.core.management import call_command
        from resources.models import Resource
        call_command('populate_resource_content', verbosity=0)
        guide = Resource.objects.get(slug='relapse-prevention-plan')
        self.assertEqual(guide.title, 'How to Write a Relapse Prevention Plan')
        self.assertNotIn('Template', guide.title)
        self.assertNotIn('Free template', guide.meta_description)

    @override_settings(PREPEND_WWW=False, SECURE_SSL_REDIRECT=False)
    def test_landing_page_links_the_guide(self):
        html = self.client.get(reverse('core:relapse_prevention_plan')).content.decode()
        url = reverse('resources:detail', kwargs={'slug': 'relapse-prevention-plan'})
        self.assertIn(f'<a href="{url}">how to write a relapse prevention plan</a>', html)
