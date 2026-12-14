import unicodedata


def strip_control_chars(text: str) -> str:
    """Remove control characters from *text*."""
    return "".join(c for c in text if unicodedata.category(c) != "Cc")
