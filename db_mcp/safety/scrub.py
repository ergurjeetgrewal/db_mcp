from __future__ import annotations
import re
from typing import Iterable
_SECRET_PATTERNS = [re.compile('(password|passwd|pwd)\\s*=\\s*([^\\s;]+)', re.IGNORECASE), re.compile('(password|passwd|pwd)\\s*:\\s*([^\\s,;]+)', re.IGNORECASE), re.compile('://([^:/@]+):([^@/]+)@', re.IGNORECASE)]

def scrub_text(message: str, secret_values: Iterable[str] | None=None) -> str:
    text = message or ''
    for value in secret_values or ():
        if value and value in text:
            text = text.replace(value, '***')
    for pattern in _SECRET_PATTERNS:
        if pattern.pattern.startswith('://'):
            text = pattern.sub('://\\1:***@', text)
        else:
            text = pattern.sub(lambda m: f'{m.group(1)}=***', text)
    return text

def safe_error_message(exc: BaseException, secret_values: Iterable[str] | None=None) -> str:
    return scrub_text(str(exc), secret_values)
