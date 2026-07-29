import re
from typing import Any, Dict, Union

# Common PII Regex Patterns
EMAIL_REGEX = re.compile(r'[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+')
PHONE_REGEX = re.compile(r'\b(?:\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b')
CREDIT_CARD_REGEX = re.compile(r'\b(?:\d[ -]*?){13,16}\b')
SSN_REGEX = re.compile(r'\b\d{3}-\d{2}-\d{4}\b')

def redact_pii_text(text: str) -> str:
    """Redacts email addresses, phone numbers, credit card numbers, and SSNs from text."""
    if not isinstance(text, str):
        return text
    text = EMAIL_REGEX.sub("[REDACTED_EMAIL]", text)
    text = PHONE_REGEX.sub("[REDACTED_PHONE]", text)
    text = CREDIT_CARD_REGEX.sub("[REDACTED_CARD]", text)
    text = SSN_REGEX.sub("[REDACTED_SSN]", text)
    return text

def redact_pii_dict(data: Union[Dict[str, Any], list, str]) -> Any:
    """Recursively redacts PII from nested dictionaries, lists, and strings."""
    if isinstance(data, str):
        return redact_pii_text(data)
    elif isinstance(data, dict):
        return {k: redact_pii_dict(v) for k, v in data.items()}
    elif isinstance(data, list):
        return [redact_pii_dict(item) for item in data]
    return data
