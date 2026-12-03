"""Generate shareable milestone badge images using badge PNG templates."""
import hashlib
import math
import os
import re
from functools import lru_cache
from io import BytesIO
from PIL import Image, ImageDraw, ImageFont
from django.conf import settings
from django.core.cache import cache


FONT_PATH = os.path.join(settings.BASE_DIR, 'static', 'fonts', 'Inter-Bold.ttf')
BADGE_DIR = os.path.join(settings.BASE_DIR, 'static', 'images', 'badges')

BADGE_STYLES = {
    'classic': {'file': 'badge-classic.jpg', 'label': 'Classic'},
    'parchment': {'file': 'badge-parchment.jpg', 'label': 'Parchment'},
    'celestial': {'file': 'badge-celestial.jpg', 'label': 'Celestial'},
    'antique': {'file': 'badge-antique.jpg', 'label': 'Antique'},
    'midnight': {'file': 'badge-midnight.jpg', 'label': 'Royal'},
    'pearl': {'file': 'badge-pearl.jpg', 'label': 'Pearl'},
    'silver': {'file': 'badge-silver.jpg', 'label': 'Silver'},
    'sunset': {'file': 'badge-sunset.jpg', 'label': 'Sunset'},
    'obsidian': {'file': 'badge-obsidian.jpg', 'label': 'Obsidian'},
    'phoenix': {'file': 'badge-phoenix.jpg', 'label': 'Phoenix'},
    'lighthouse': {'file': 'badge-lighthouse.jpg', 'label': 'Lighthouse'},
    'winter': {'file': 'badge-winter.jpg', 'label': 'Winter'},
    'blossom': {'file': 'badge-blossom.jpg', 'label': 'Blossom'},
    'anchor': {'file': 'badge-anchor.jpg', 'label': 'Anchor'},
    'dove': {'file': 'badge-dove.jpg', 'label': 'Dove'},
    'mountain': {'file': 'badge-mountain.jpg', 'label': 'Mountain'},
    # Added 2026-09-26 (Nano Banana Pro, from the classic layout).
    'rosegold': {'file': 'badge-rosegold.jpg', 'label': 'Rose Gold'},
    'emerald': {'file': 'badge-emerald.jpg', 'label': 'Emerald'},
    'artdeco': {'file': 'badge-artdeco.jpg', 'label': 'Art Deco'},
    'stainedglass': {'file': 'badge-stainedglass.jpg', 'label': 'Stained Glass'},
    'sunrise': {'file': 'badge-sunrise.jpg', 'label': 'Sunrise'},
    'sapphire': {'file': 'badge-sapphire.jpg', 'label': 'Sapphire'},
    'onyx': {'file': 'badge-onyx.jpg', 'label': 'Onyx'},
    'olive': {'file': 'badge-olive.jpg', 'label': 'Olive Branch'},
}

# Styles available to anonymous (non-signed-in) visitors. The rest are gated
# behind a free account — signup unlocks the full collection.
FREE_BADGE_STYLES = {'classic', 'silver', 'mountain'}

# Fraction of badge width where the gold center circle sits for text.
# All "My Recovery Pal" medallion templates share the same center-circle layout.
CENTER_WIDTH_RATIO = 0.34

# Brand watermark burned into every generated image so each share/download/OG
# preview carries attribution back to the site ("every share is an ad").
WATERMARK_TEXT = 'myrecoverypal.com'

TIME_FORMATS = {
    'days': 'Days',
    'months': 'Months',
    'years': 'Years',
    'years_num': 'Years (5)',
    'auto': 'Auto',
}

# Preset colors users can pick from
TEXT_COLORS = {
    'white': (255, 255, 255),
    'gold': (212, 175, 55),
    'silver': (192, 192, 192),
    'black': (20, 20, 20),
    'cream': (255, 253, 208),
    'bronze': (140, 110, 50),
}


# Optional short message printed under the time and name ("One day at a time").
MESSAGE_MAX_LENGTH = 40
MESSAGE_MAX_LINES = 3


# Curved text along the top rim, where "MY RECOVERY PAL" sits on the branded
# artwork (measured on all 24 designs: the lettering's baseline is ~71.5% of
# the radius out, caps reach ~80.5%, and it spans about 48 degrees either side
# of straight up). Only drawn on the plain artwork.
TOP_TEXT_MAX_LENGTH = 30
TOP_TEXT_BASELINE = 0.715
TOP_TEXT_CAP_HEIGHT = 0.09
TOP_TEXT_SPAN_DEG = 96


def clean_top_text(text):
    """Same characters as the message, at most 30, printed in capitals on the rim."""
    text = re.sub(r"[^\w\s.,!?&'’:-]", '', text or '')
    return ' '.join(text.split())[:TOP_TEXT_MAX_LENGTH].strip()


def clean_message(text):
    """Letters, numbers, spaces and everyday punctuation, on one line, at most 40 characters."""
    text = re.sub(r"[^\w\s.,!?&'’:-]", '', text or '')
    return ' '.join(text.split())[:MESSAGE_MAX_LENGTH].strip()


def _hex_to_rgb(hex_str):
    """Convert '#RRGGBB' to (R, G, B) tuple."""
    hex_str = hex_str.lstrip('#')
    if len(hex_str) == 6:
        return tuple(int(hex_str[i:i+2], 16) for i in (0, 2, 4))
    return (255, 255, 255)


def _int_to_roman(num):
    """Convert an integer (1-3999) to a Roman numeral string, AA-coin style."""
    if num < 1:
        return 'I'
    if num > 3999:
        return str(num)
    vals = [
        (1000, 'M'), (900, 'CM'), (500, 'D'), (400, 'CD'),
        (100, 'C'), (90, 'XC'), (50, 'L'), (40, 'XL'),
        (10, 'X'), (9, 'IX'), (5, 'V'), (4, 'IV'), (1, 'I'),
    ]
    result = ''
    for value, numeral in vals:
        while num >= value:
            result += numeral
            num -= value
    return result


def format_sobriety_time(days, fmt='auto'):
    """Format sobriety time as (primary, subtitle) for the badge center circle.

    Years render as a bare Roman numeral (no "Years" word), matching AA medallion
    tradition; 'years_num' shows them as a number with "Years" below instead. Months and days render as a large number with the unit label stacked
    below it.
    """
    if fmt == 'days':
        return (f'{days:,}', 'Day' if days == 1 else 'Days')

    if fmt == 'months':
        total_months = max(1, days // 30)
        return (f'{total_months}', 'Month' if total_months == 1 else 'Months')

    if fmt == 'years':
        total_years = max(1, days // 365)
        return (_int_to_roman(total_years), '')

    if fmt == 'years_num':
        total_years = max(1, days // 365)
        return (f'{total_years}', 'Year' if total_years == 1 else 'Years')

    # auto: pick the largest unit that reads naturally
    if days < 30:
        return (f'{days}', 'Day' if days == 1 else 'Days')
    if days < 365:
        months = days // 30
        return (f'{months}', 'Month' if months == 1 else 'Months')
    years = days // 365
    return (_int_to_roman(years), '')


def _draw_outlined_text(draw, x, y, text, font, fill, outline_width):
    """Draw text with a dark outline for readability."""
    # Outline color: dark version of fill or black
    outline_color = (0, 0, 0, 220)
    for dx in range(-outline_width, outline_width + 1):
        for dy in range(-outline_width, outline_width + 1):
            if dx != 0 or dy != 0:
                draw.text((x + dx, y + dy), text, fill=outline_color, font=font)
    draw.text((x, y), text, fill=fill, font=font)


@lru_cache(maxsize=256)
def _load_font(size):
    try:
        return ImageFont.truetype(FONT_PATH, size)
    except OSError:
        return ImageFont.load_default()


def _fit_font_to_width(draw, text, max_font, max_width, min_font=24):
    """Return the largest font (<= max_font) whose rendered text fits within max_width."""
    size = max_font
    while size > min_font:
        font = _load_font(size)
        bbox = draw.textbbox((0, 0), text, font=font)
        if (bbox[2] - bbox[0]) <= max_width:
            return font, size
        size -= 2
    return _load_font(min_font), min_font


def generate_milestone_image(days, style='classic', name='', time_format='auto',
                              text_y=50, font_size=110, color='white', outline=True,
                              size=1080, watermark=True, message='', plain=False, top_text=''):
    """Generate a personalized milestone badge image.

    Places the sobriety time inside the gold center circle of the badge,
    auto-shrinking the font if the text would overflow the circle.

    Args:
        days: Number of days sober.
        style: Badge style key from BADGE_STYLES.
        name: Optional display name to include on the badge.
        time_format: How to display sobriety time (days/months/years/etc).
        text_y: Vertical position as percentage (0=top, 100=bottom). 50 = center.
        font_size: Maximum font size in pixels (24-160). Shrinks to fit circle.
        color: Color name from TEXT_COLORS or hex '#RRGGBB'.
        outline: Whether to draw a dark outline around text.
        size: Output edge length in px. Layout is designed at 1080 and scaled,
            so the HD pack (2048) looks identical, just sharper.
        watermark: Burn in the site URL. Only the paid HD pack turns it off.
        message: Optional short message under the time and name (see clean_message).
        plain: Use the artwork without "MY RECOVERY PAL" on the rim. Callers
            decide who gets it (see views.milestone_image_view).
        top_text: Optional words curved along the top rim (see clean_top_text).
            Implies plain, since the rim is where the branding sits.
    """
    params = (f'{days}_{style}_{time_format}_{text_y}_{font_size}_{color}_{int(outline)}_'
              f'{name.strip()[:30] if name else ""}')
    if size != 1080 or not watermark:
        params += f'_{size}_{int(watermark)}'
    if message:
        params += f'_msg={clean_message(message)}'
    if plain or top_text:
        params += '_plain'
    if top_text:
        params += f'_top={clean_top_text(top_text)}'
    cache_key = f'milestone_v11_{hashlib.md5(params.encode()).hexdigest()}'
    cached = cache.get(cache_key)
    if cached:
        return cached

    final = milestone_badge_image(days, style, name, time_format, text_y, font_size,
                                  color, outline, size, watermark, message, plain, top_text)
    buffer = BytesIO()
    final.save(buffer, 'PNG', optimize=True)
    img_bytes = buffer.getvalue()

    cache.set(cache_key, img_bytes, 86400)
    return img_bytes


def milestone_badge_image(days, style='classic', name='', time_format='auto',
                          text_y=50, font_size=110, color='white', outline=True,
                          size=1080, watermark=True, message='', plain=False, top_text=''):
    """Validate the badge options and return the rendered badge as an RGB PIL image."""
    if style not in BADGE_STYLES:
        style = 'classic'
    if time_format not in TIME_FORMATS:
        time_format = 'auto'
    text_y = max(0, min(100, int(text_y)))
    font_size = max(24, min(160, int(font_size)))
    safe_name = name.strip()[:30] if name else ''
    if color.startswith('#'):
        rgb = _hex_to_rgb(color)
    else:
        rgb = TEXT_COLORS.get(color, TEXT_COLORS['white'])
    return render_badge(days, style, safe_name, time_format, text_y, font_size, (*rgb, 255),
                        outline, size, watermark, clean_message(message), bool(plain),
                        clean_top_text(top_text))


def plain_template_path(style):
    """The artwork without "MY RECOVERY PAL" on the rim: badge-<style>-plain.jpg."""
    return os.path.join(BADGE_DIR, BADGE_STYLES[style]['file'].replace('.jpg', '-plain.jpg'))


@lru_cache(maxsize=8)
def _load_template(style, size, plain=False):
    """Badge artwork resized to `size` — cached, since the source JPEGs are 2048px."""
    path = os.path.join(BADGE_DIR, BADGE_STYLES[style]['file'])
    if plain and os.path.exists(plain_template_path(style)):
        path = plain_template_path(style)
    return Image.open(path).convert('RGBA').resize((size, size), Image.LANCZOS)


def _draw_rim_text(overlay, text, fill, outline, scale):
    """Draw `text` curved clockwise along the top rim, centered on straight up.

    Each letter is drawn upright on its own tile, then rotated about the middle
    of its baseline and placed on the baseline circle, so the tops of the letters
    face outward like the original rim lettering.
    """
    size = overlay.size[0]
    cx = cy = size / 2
    half = size / 2
    r_base = half * TOP_TEXT_BASELINE
    span = math.radians(TOP_TEXT_SPAN_DEG)
    probe = ImageDraw.Draw(Image.new('L', (1, 1)))

    def measure(fs):
        font = _load_font(fs)
        tracking = fs * 0.12
        widths = [font.getlength(ch) + tracking for ch in text]
        cap = probe.textbbox((0, 0), 'H', font=font)
        return font, widths, cap[3] - cap[1]

    # Largest size whose caps fit the rim band and whose arc fits the span; the
    # arc is measured at the middle of the letters, where they look evenly spaced.
    fs = round(80 * scale)
    font, widths, cap_h = measure(fs)
    while fs > round(22 * scale) and (cap_h > half * TOP_TEXT_CAP_HEIGHT
                                       or sum(widths) / (r_base + cap_h / 2) > span):
        fs -= 1
        font, widths, cap_h = measure(fs)

    r_mid = r_base + cap_h / 2
    stroke = max(1, round(2 * scale)) if outline else 0
    tile = int(fs * 2.4)
    theta = -sum(widths) / r_mid / 2
    for ch, w in zip(text, widths):
        theta += w / 2 / r_mid
        if not ch.isspace():
            glyph = Image.new('RGBA', (tile, tile), (0, 0, 0, 0))
            ImageDraw.Draw(glyph).text((tile / 2, tile / 2), ch, font=font, fill=fill, anchor='ms',
                                       stroke_width=stroke, stroke_fill=(0, 0, 0, 220))
            glyph = glyph.rotate(-math.degrees(theta), resample=Image.BICUBIC)
            x = cx + r_base * math.sin(theta) - tile / 2
            y = cy - r_base * math.cos(theta) - tile / 2
            overlay.alpha_composite(glyph, (round(x), round(y)))
        theta += w / 2 / r_mid


def _wrap_lines(draw, text, font, max_width):
    """Greedy word wrap; a word too long for a line is split between characters."""
    def width(t):
        b = draw.textbbox((0, 0), t, font=font)
        return b[2] - b[0]

    lines, line = [], ''
    for word in text.split():
        while width(word) > max_width and len(word) > 1:
            cut = len(word) - 1
            while cut > 1 and width(word[:cut]) > max_width:
                cut -= 1
            if line:
                lines.append(line)
                line = ''
            lines.append(word[:cut])
            word = word[cut:]
        candidate = f'{line} {word}'.strip()
        if line and width(candidate) > max_width:
            lines.append(line)
            line = word
        else:
            line = candidate
    if line:
        lines.append(line)
    return lines


def _layout_center_text(draw, primary_text, unit_text, safe_name, message, font_size,
                        max_text_width, scale):
    """Fonts and line sizes for the center stack at this primary font size."""
    font_time, fitted_size = _fit_font_to_width(draw, primary_text, font_size, max_text_width,
                                                min_font=round(24 * scale))
    layout = {'font_time': font_time, 'bbox': draw.textbbox((0, 0), primary_text, font=font_time),
              'unit': None, 'name': None, 'message': []}
    th = layout['bbox'][3] - layout['bbox'][1]
    total_h = th

    # Unit label ("Months"/"Days") sits under the number at ~42% of the primary size.
    if unit_text:
        unit_target_size = max(round(20 * scale), int(fitted_size * 0.42))
        unit_font, _ = _fit_font_to_width(draw, unit_text, unit_target_size, max_text_width,
                                          min_font=round(16 * scale))
        ubbox = draw.textbbox((0, 0), unit_text, font=unit_font)
        unit_gap = max(round(10 * scale), int(fitted_size * 0.16))
        layout['unit'] = (unit_font, ubbox, unit_gap)
        total_h += unit_gap + ubbox[3] - ubbox[1]

    name_size = max(round(20 * scale), fitted_size - round(24 * scale))
    if safe_name:
        if message:
            # Leave room for the message: the name drops to the message's scale.
            name_size = max(round(24 * scale), int(fitted_size * 0.5))
        font_name, _ = _fit_font_to_width(draw, safe_name, name_size, max_text_width,
                                          min_font=round(24 * scale))
        nbbox = draw.textbbox((0, 0), safe_name, font=font_name)
        name_gap = round(24 * scale) if not message else max(round(12 * scale),
                                                             int(fitted_size * 0.16))
        layout['name'] = (font_name, nbbox, name_gap)
        total_h += name_gap + nbbox[3] - nbbox[1]

    if message:
        # The lower part of the circle is narrower, so message lines get less width.
        msg_width = int(max_text_width * 0.82)
        msg_size = max(round(20 * scale), int(fitted_size * 0.34))
        min_msg = round(18 * scale)
        while True:
            msg_font = _load_font(msg_size)
            lines = _wrap_lines(draw, message, msg_font, msg_width)
            if len(lines) <= MESSAGE_MAX_LINES or msg_size <= min_msg:
                break
            msg_size -= 2
        lines = lines[:MESSAGE_MAX_LINES]
        hg = draw.textbbox((0, 0), 'Hg', font=msg_font)
        line_h = hg[3] - hg[1]
        line_gap = max(1, round(6 * scale))
        msg_gap = max(round(12 * scale), int(fitted_size * 0.16))
        layout['message'] = lines
        layout['message_font'] = msg_font
        layout['message_line'] = (hg, line_gap, msg_gap)
        total_h += msg_gap + len(lines) * line_h + (len(lines) - 1) * line_gap

    layout['total_h'] = total_h
    return layout


def render_badge(days, style, safe_name, time_format, text_y, font_size, fill,
                 outline, size, watermark, message='', plain=False, top_text=''):
    """Draw the badge and return it as an RGB PIL image (inputs already validated)."""
    badge = _load_template(style, size, plain or bool(top_text))
    target = size
    # Every pixel measurement below is tuned for a 1080px badge; scale them.
    scale = target / 1080
    font_size = round(font_size * scale)

    overlay = Image.new('RGBA', (target, target), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    cx = target // 2
    primary_text, unit_text = format_sobriety_time(days, time_format)

    # Fit the text to the gold center circle: width for every line, and when a
    # message is added, height for the whole stack (shrinking the number to make room).
    max_text_width = int(target * CENTER_WIDTH_RATIO) - round(20 * scale)
    max_stack_h = int(target * CENTER_WIDTH_RATIO) - round(40 * scale)
    layout = _layout_center_text(draw, primary_text, unit_text, safe_name, message,
                                 font_size, max_text_width, scale)
    while message and layout['total_h'] > max_stack_h and font_size > round(40 * scale):
        font_size -= round(6 * scale) or 1
        layout = _layout_center_text(draw, primary_text, unit_text, safe_name, message,
                                     font_size, max_text_width, scale)

    # text_y percentage → pixel position. At 50% the text sits centered on the badge.
    margin = round(40 * scale)
    usable = target - 2 * margin
    pixel_y_anchor = margin + int(usable * text_y / 100)

    # Center the stack vertically on the anchor Y. Positions use each glyph run's
    # visual bounds: Pillow draws text with an internal top offset (bbox[1]) that
    # grows with font size, so stacking by draw origin alone makes lines collide.
    outline_w = max(1, round(3 * scale)) if outline else 0

    def draw_line(text, font, bbox, top, width):
        x = cx - (bbox[2] - bbox[0]) // 2 - bbox[0]
        y = top - bbox[1]
        if outline:
            _draw_outlined_text(draw, x, y, text, font, fill, width)
        else:
            draw.text((x, y), text, fill=fill, font=font)

    top = pixel_y_anchor - layout['total_h'] // 2
    bbox = layout['bbox']
    draw_line(primary_text, layout['font_time'], bbox, top, outline_w)
    top += bbox[3] - bbox[1]

    if layout['unit']:
        unit_font, ubbox, unit_gap = layout['unit']
        top += unit_gap
        draw_line(unit_text, unit_font, ubbox, top, max(1, outline_w - 1))
        top += ubbox[3] - ubbox[1]

    if layout['name']:
        font_name, nbbox, name_gap = layout['name']
        top += name_gap
        draw_line(safe_name, font_name, nbbox, top, max(1, outline_w - 1))
        top += nbbox[3] - nbbox[1]

    if layout['message']:
        msg_font = layout['message_font']
        hg, line_gap, msg_gap = layout['message_line']
        top += msg_gap
        for line in layout['message']:
            lbbox = draw.textbbox((0, 0), line, font=msg_font)
            # Lines share one height so mixed ascenders/descenders keep even spacing.
            draw_line(line, msg_font, (lbbox[0], hg[1], lbbox[2], hg[3]), top,
                      max(1, outline_w - 1))
            top += hg[3] - hg[1] + line_gap

    if top_text:
        _draw_rim_text(overlay, top_text.upper(), fill, outline, scale)

    # Brand watermark: centered near the bottom edge, semi-transparent white with a
    # dark outline so it stays legible on both light and dark badge templates.
    if watermark:
        wm_font = _load_font(round(30 * scale))
        wbbox = draw.textbbox((0, 0), WATERMARK_TEXT, font=wm_font)
        ww = wbbox[2] - wbbox[0]
        wm_x = cx - ww // 2
        wm_y = target - round(58 * scale)
        _draw_outlined_text(draw, wm_x, wm_y, WATERMARK_TEXT, wm_font, (255, 255, 255, 210),
                            max(1, round(2 * scale)))

    return Image.alpha_composite(badge, overlay).convert('RGB')


def generate_story_image(days, **badge_kwargs):
    """Portrait 1080x1920 story / phone-wallpaper version of a medallion (no watermark).

    The medallion sits centred over a blurred, darkened blow-up of itself, so
    the background always matches whichever style was chosen.
    """
    from PIL import ImageEnhance, ImageFilter

    badge_kwargs.update(size=1080, watermark=False)
    badge = Image.open(BytesIO(generate_milestone_image(days, **badge_kwargs))).convert('RGB')
    width, height = 1080, 1920

    background = badge.resize((height, height), Image.LANCZOS)
    left = (height - width) // 2
    background = background.crop((left, 0, left + width, height))
    background = background.filter(ImageFilter.GaussianBlur(40))
    background = ImageEnhance.Brightness(background).enhance(0.45)

    medallion = badge.resize((960, 960), Image.LANCZOS)
    background.paste(medallion, ((width - 960) // 2, (height - 960) // 2))

    buffer = BytesIO()
    background.save(buffer, 'PNG', optimize=True)
    return buffer.getvalue()
