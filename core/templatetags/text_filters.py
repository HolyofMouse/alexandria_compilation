import re
from django import template

register = template.Library()


@register.filter
def strip_markdown(value):
    """
    Strips raw markdown syntax (headers #, ##, bold, links, code)
    to produce clean, plain snippet preview text.
    """
    if not value:
        return ''
    text = str(value)
    # Remove all markdown headers #, ##, ### anywhere
    text = re.sub(r'#{1,6}\s*', '', text)
    # Remove bold, italics
    text = re.sub(r'\*{1,3}(.+?)\*{1,3}', r'\1', text)
    text = re.sub(r'_{1,3}(.+?)_{1,3}', r'\1', text)
    # Remove code blocks and inline code
    text = re.sub(r'`{1,3}(.+?)`{1,3}', r'\1', text)
    # Remove links [text](url) -> text
    text = re.sub(r'\[(.+?)\]\([^)]+\)', r'\1', text)
    # Remove list bullets
    text = re.sub(r'^[-*+]\s+', '', text, flags=re.MULTILINE)
    text = re.sub(r'^\d+\.\s*', '', text, flags=re.MULTILINE)
    # Normalize whitespaces and line breaks
    text = re.sub(r'[\r\n]+', ' ', text)
    return ' '.join(text.split())
