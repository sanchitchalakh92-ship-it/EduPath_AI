import re

PATTERNS = [(r"[\w.+-]+@[\w-]+\.[\w.]+", "[email]"),
            (r"(https?://|www\.)\S+|\b(linkedin|github)\.com/\S+", "[link]"),
            (r"(?<!\w)\+?\d[\d\s()-]{8,}\d", "[number]")]

def redact(text, full_name=""):
    """Best effort: removes emails, links, long numbers and the account holder's name."""
    for pattern, repl in PATTERNS:
        text = re.sub(pattern, repl, text, flags=re.I)
    for part in (full_name or "").split():
        if len(part) > 2:
            text = re.sub(rf"\b{re.escape(part)}\b", "[name]", text, flags=re.I)
    return text
