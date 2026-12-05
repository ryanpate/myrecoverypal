"""FAQPage markup built from the same (question, answer-html) list a page
shows, so the visible FAQ and the structured data can't drift apart."""
import html as htmllib
import json

from django.utils.html import strip_tags


def faq_schema_json(faqs):
    """Questions and answers may hold entities or links; the schema gets plain text."""
    return json.dumps({
        '@context': 'https://schema.org',
        '@type': 'FAQPage',
        'mainEntity': [{
            '@type': 'Question',
            'name': htmllib.unescape(strip_tags(q)),
            'acceptedAnswer': {'@type': 'Answer', 'text': htmllib.unescape(strip_tags(a))},
        } for q, a in faqs],
    }, ensure_ascii=False)
