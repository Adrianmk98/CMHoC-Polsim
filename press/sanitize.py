"""HTML sanitizing for press release content (written with Quill - see form.html)."""
import bleach

ALLOWED_TAGS = [
    'p', 'br', 'strong', 'em', 'u', 's', 'blockquote', 'pre', 'code',
    'h1', 'h2', 'h3', 'ol', 'ul', 'li', 'a', 'img', 'span',
]

ALLOWED_ATTRIBUTES = {
    'a': ['href', 'target', 'rel'],
    'img': ['src', 'alt'],
    'li': ['data-list'],
    'ol': ['data-list'],
    'span': ['class'],
    'pre': ['class'],
    'p': ['class'],
}

# data: covers Quill's base64-embedded images (see upload_image view).
ALLOWED_PROTOCOLS = ['http', 'https', 'mailto', 'data']


def clean_press_html(html):
    if not html:
        return html
    return bleach.clean(
        html,
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        protocols=ALLOWED_PROTOCOLS,
        strip=True,
    )
