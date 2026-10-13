"""Display-name contact-detail filter (launch-final default 5; docs/API.md "Display names").

A display name is shown to people the athlete shares with (coaches, guardians), and many
athletes are minors, so it must not carry a way to contact the person outside Zamor.
`contains_contact_details` rejects phone numbers, email addresses, URLs and domains, @handles
and messaging/social-app handles, including common evasions: spaced or punctuated digits,
Unicode and full-width digits, "at"/"dot" spelled out, and spelled-out digit runs.

It is a deterministic filter, not a guarantee; false positives are acceptable (the athlete picks
another name) and the API never echoes the rejected value.
"""

import re
import unicodedata

MAX_DIGITS = 6
"""More than this many digits anywhere in a name reads as a phone number (or part of one)."""

_DIGIT_WORDS = {
    "zero",
    "oh",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
}
_SPELLED_DIGIT_RUN = 5
"""This many spelled-out digits in a row ("nine one two three four") count as a number."""

_SOCIAL = (
    "snapchat",
    "snap",
    "insta",
    "instagram",
    "ig",
    "tiktok",
    "tik tok",
    "whatsapp",
    "whats app",
    "telegram",
    "tg",
    "discord",
    "kik",
    "wechat",
    "facebook",
    "fb",
    "twitter",
    "threads",
    "signal",
    "skype",
    "onlyfans",
    "youtube",
    "twitch",
)
_SOCIAL_RE = re.compile(
    r"(?<![a-z0-9])(?:" + "|".join(re.escape(word) for word in _SOCIAL) + r")(?![a-z0-9])"
    r"\s*(?::|-|=|>|/|\bis\b|\bat\b)?\s*[a-z0-9_.]{2,}"
)
_SOCIAL_LABEL_RE = re.compile(
    r"(?<![a-z0-9])(?:" + "|".join(re.escape(word) for word in _SOCIAL) + r"|sc|wa)\s*:"
)
_EMAIL_PROVIDERS = re.compile(
    r"(?:gmail|googlemail|yahoo|hotmail|outlook|live\.com|icloud|protonmail|proton\.me|aol|gmx|"
    r"yandex|mail\.ru)"
)
_AT_HANDLE = re.compile(r"@\s*[a-z0-9_.]")
_AT_WORD = r"(?:@|\(\s*at\s*\)|\[\s*at\s*\]|\{\s*at\s*\}|(?<![a-z])at(?![a-z]))"
_DOT_WORD = r"(?:\.|\(\s*dot\s*\)|\[\s*dot\s*\]|\{\s*dot\s*\}|(?<![a-z])dot(?![a-z]))"
_TLDS = (
    "com|net|org|io|co|me|app|gg|ly|tv|xyz|info|biz|uk|us|de|fr|es|it|hr|rs|ba|si|at|ch|nl|be|"
    "eu|ru|link|site|online|club|live|shop|page|dev|ai|ca|au|pl|cz|sk|hu|ro|bg|gr|pt|se|no|dk|fi|"
    "ie|in|br|mx|ar|cl|jp|cn|kr|to|ws|cc|fm|bio|lnk|tk|ml|ga|cf|gq|top|online"
)
_EMAIL_RE = re.compile(
    r"[a-z0-9._%+-]+\s*" + _AT_WORD + r"\s*[a-z0-9-]+(?:\s*" + _DOT_WORD + r"\s*[a-z0-9-]+)*"
    r"\s*" + _DOT_WORD + r"\s*(?:" + _TLDS + r")(?![a-z])"
)
_URL_RE = re.compile(r"(?:https?\s*:\s*/\s*/|www\s*" + _DOT_WORD + r"|://)")
_DOMAIN_RE = re.compile(
    r"(?<![a-z0-9])[a-z0-9][a-z0-9-]{1,62}\s*" + _DOT_WORD + r"\s*(?:" + _TLDS + r")(?![a-z0-9])"
)


def normalise(value: str) -> str:
    """NFKC (full-width and compatibility characters become ASCII where possible), every Unicode
    decimal digit becomes its ASCII digit, zero-width characters are removed, lowercased."""
    text = unicodedata.normalize("NFKC", value)
    out: list[str] = []
    for char in text:
        if unicodedata.category(char) == "Cf":  # zero-width joiners, BOMs, direction marks
            continue
        if char.isdigit():
            digit = unicodedata.digit(char, None)
            if digit is not None:
                out.append(str(digit))
                continue
        out.append(char)
    return "".join(out).lower()


def _spelled_digits(text: str) -> bool:
    run = 0
    for word in re.findall(r"[a-z]+|\d", text):
        if word in _DIGIT_WORDS or word.isdigit():
            run += 1
            if run >= _SPELLED_DIGIT_RUN:
                return True
        else:
            run = 0
    return False


def contains_contact_details(value: str) -> bool:
    """True when `value` looks like it carries a phone number, an email address, a URL or
    domain, an @handle or a messaging/social-app handle."""
    text = normalise(value)
    if sum(char.isdigit() for char in text) > MAX_DIGITS:
        return True
    if _spelled_digits(text):
        return True
    if _AT_HANDLE.search(text) or "@" in text:
        return True
    if _EMAIL_RE.search(text) or _EMAIL_PROVIDERS.search(text):
        return True
    if _URL_RE.search(text) or _DOMAIN_RE.search(text):
        return True
    return bool(_SOCIAL_RE.search(text) or _SOCIAL_LABEL_RE.search(text))
