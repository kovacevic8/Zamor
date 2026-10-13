"""Display-name contact-detail filter (launch-final default 5; docs/API.md "Display names").

A display name is shown to people the athlete shares with (coaches, guardians), and many
athletes are minors, so it must not carry a way to contact the person outside Zamor.
`contains_contact_details` rejects phone numbers, email addresses, URLs and domains, @handles
and messaging/social-app handles, including common evasions: spaced or punctuated digits,
Unicode and full-width digits, combining marks, Cyrillic/Greek look-alike letters, "at"/"dot"
spelled out, spelled-out digit runs and link shorteners.

Every pattern runs in linear (or, for an 80-character name, trivially bounded) time: spelled
"at"/"dot" forms are first rewritten to `@` and `.` in one pass (`_linked`), and the patterns
that follow have no nested or overlapping repetition (final review: the earlier email pattern
backtracked catastrophically on "1at1dot1dot1...").

It is a deterministic filter, not a guarantee; false positives are acceptable (the athlete picks
another name) and the API never echoes the rejected value.
"""

import re
import unicodedata

MAX_DIGITS = 6
"""More than this many ASCII digits in one run reads as a phone number (or part of one)."""
_DIGIT_RUN_RE = re.compile(r"\d(?:(?:[^0-9a-z]{0,3}|[^0-9a-z]?[a-z][^0-9a-z]?)\d)*")
"""A run of digits: digits separated by at most three non-letters ("091 - 234") or by one
letter with at most one non-letter either side ("5a5b5c"). The two gap forms are disjoint (one
has a letter, the other none), so matching is linear. Digits further apart ("Ana 2010 ... Team
22") are separate runs, so ordinary names with a year and a squad number stay allowed."""

_DIGIT_WORDS = frozenset(
    {"zero", "oh", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"}
)
_SPELLED_DIGIT_RUN = 5
"""A run of this many digits in a row, written as words and digit groups ("nine one two three
four", "nine 1 two 3 four"), counts as a number when at least `_MIN_SPELLED` of them are words,
or when one is a word and the run has more than `MAX_DIGITS` digits ("091 two 345 678").
Bare digits alone are only the `MAX_DIGITS` rule ("Ana 12345" is allowed)."""
_MIN_SPELLED = 2
_TOKEN_RE = re.compile(r"[a-z]+|\d+")

_STRONG_SOCIAL = (
    "snapchat",
    "insta",
    "instagram",
    "tiktok",
    "tik tok",
    "whatsapp",
    "whats app",
    "telegram",
    "discord",
    "kik",
    "wechat",
    "facebook",
    "twitter",
    "skype",
    "onlyfans",
    "youtube",
    "twitch",
)
"""App names that are not ordinary words: followed by any handle-like word, refused."""
_WEAK_SOCIAL = ("snap", "ig", "tg", "fb", "threads", "signal")
"""App names that are also words or initials ("Snap Dragon", "Ig Nobel"): refused only before
a handle-like token (with a digit, `_` or `.`) or after an explicit separator (`:`, `->`, `=>`,
`=`, `>`, `/`, `@`)."""
_SOCIAL = _STRONG_SOCIAL + _WEAK_SOCIAL


def _words(words: tuple[str, ...]) -> str:
    return r"(?<![a-z0-9])(?:" + "|".join(re.escape(word) for word in words) + r")(?![a-z0-9])"


_SEPARATOR = r"(?:->|=>|:-|:|=|>|/|@|-|\bis\b|\bat\b)"
_EXPLICIT_SEPARATOR = r"(?:->|=>|:-|:|=|>|/|@)"
_SOCIAL_RE = re.compile(
    # strong name, optional separator, a handle of 2+ characters
    _words(_STRONG_SOCIAL)
    + r"\s*(?:" + _SEPARATOR + r"\s*)?[a-z0-9_.]{2}"
    # weak name: an explicit separator then a handle, or a handle-like token (letters, then a
    # digit, `_` or `.`)
    + "|" + _words(_WEAK_SOCIAL)
    + r"\s*(?:" + _EXPLICIT_SEPARATOR + r"\s*[a-z0-9_.]{2}|(?:" + _SEPARATOR
    + r"\s*)?[a-z]*[0-9_.])"
)  # fmt: skip
_SOCIAL_LABEL_RE = re.compile(
    r"(?<![a-z0-9])(?:" + "|".join(re.escape(word) for word in _SOCIAL) + r"|sc|wa)\s*:"
)
_EMAIL_PROVIDERS = re.compile(
    r"(?<![a-z0-9])(?:gmail|googlemail|yahoo|hotmail|outlook|live\.com|icloud|protonmail|"
    r"proton\.me|aol|gmx|yandex|mail\.ru)(?![a-z0-9])"
)
"""Whole words only: "Paola", "Paolo" and "Kaolin" contain "aol" and are names."""
_TLDS = (
    "com|net|org|io|co|me|app|gg|ly|tv|xyz|info|biz|uk|us|de|fr|es|it|hr|rs|ba|si|at|ch|nl|be|"
    "eu|ru|link|site|online|club|live|shop|page|dev|ai|ca|au|pl|cz|sk|hu|ro|bg|gr|pt|se|no|dk|fi|"
    "ie|in|br|mx|ar|cl|jp|cn|kr|to|ws|cc|fm|bio|lnk|tk|ml|ga|cf|gq|top|ee|sh|im|gl|so"
)
_SPELLED_AT_RE = re.compile(
    r"\s*(?:\(\s*at\s*\)|\[\s*at\s*\]|\{\s*at\s*\}|(?<![a-z])at(?![a-z])|@)\s*"
)
_SPELLED_DOT_RE = re.compile(
    r"\s*(?:\(\s*dot\s*\)|\[\s*dot\s*\]|\{\s*dot\s*\}|(?<![a-z])dot(?![a-z]))\s*|\s+\.\s*"
)
"""Spelled or bracketed dots, and a "." with a space before it ("example . com"). A "." right
after a word with a space after it ("Ma. De", "Dr. Kim") is an abbreviation and is kept."""
_EMAIL_DOMAIN_RE = re.compile(r"@[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:" + _TLDS + r")(?![a-z0-9])")
"""After `_linked`: an `@` followed by a domain (each repetition consumes a ".", so the match
is unambiguous)."""
_DOMAIN_RE = re.compile(r"(?<![a-z0-9])[a-z0-9][a-z0-9-]{1,62}\.(?:" + _TLDS + r")(?![a-z0-9])")
_URL_RE = re.compile(r"https?\s*:\s*/\s*/|www\.|://")
_LINK_HOSTS_RE = re.compile(
    r"(?<![a-z0-9])(?:t\.me|x\.com|linktr\.ee|wa\.me|ig\.me|m\.me|fb\.me|bit\.ly|discord\.gg|"
    r"youtu\.be|tinyurl\.com|lnk\.bio|beacons\.ai)(?![a-z0-9])"
)
"""Link hosts and shorteners, including one-letter ones the domain rule cannot see."""
_PATH_LINK_RE = re.compile(r"(?<![a-z0-9])[a-z0-9][a-z0-9-]*\.[a-z]{2,}/\S")
"""Any `label.tld/path`, whatever the top-level domain."""

_CONFUSABLES = str.maketrans(
    {
        # Cyrillic letters that look like Latin ones (lower case; text is lowercased first).
        "\u0430": "a",
        "\u0432": "b",
        "\u0435": "e",
        "\u0451": "e",
        "\u043a": "k",
        "\u043c": "m",
        "\u043d": "h",
        "\u043e": "o",
        "\u0440": "p",
        "\u0441": "c",
        "\u0442": "t",
        "\u0443": "y",
        "\u0445": "x",
        "\u0456": "i",
        "\u0458": "j",
        "\u0455": "s",
        "\u0501": "d",
        "\u04cf": "l",
        "\u0261": "g",
        # Greek.
        "\u03b1": "a",
        "\u03b2": "b",
        "\u03b5": "e",
        "\u03b9": "i",
        "\u03ba": "k",
        "\u03bc": "u",
        "\u03bd": "v",
        "\u03bf": "o",
        "\u03c1": "p",
        "\u03c4": "t",
        "\u03c5": "u",
        "\u03c7": "x",
        "\u03c9": "w",
    }
)
"""A small fold of Cyrillic and Greek letters that look Latin, applied before matching only
(the stored name is never changed). Not the full Unicode confusables list."""


def normalise(value: str) -> str:
    """NFKD, then combining marks (strikethrough, underline, accents) dropped, then NFKC
    (full-width and compatibility characters become ASCII where possible); every Unicode
    decimal digit becomes its ASCII digit, zero-width characters are removed, lowercased, and
    Cyrillic / Greek look-alikes folded to Latin."""
    decomposed = unicodedata.normalize("NFKD", value)
    stripped = "".join(c for c in decomposed if unicodedata.category(c) not in {"Mn", "Me"})
    text = unicodedata.normalize("NFKC", stripped)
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
    return "".join(out).lower().translate(_CONFUSABLES)


def _linked(text: str) -> str:
    """`text` with spelled and bracketed "at" / "dot" forms (and the spaces around them, or
    around a spaced-out ".") rewritten to `@` and `.` in one linear pass each: the email, domain,
    URL and link patterns then see "ana at mail dot com" as "ana@mail.com". Used for those
    patterns only (the word "at" in "Ana at home" is not an `@` for the handle rule)."""
    return _SPELLED_DOT_RE.sub(".", _SPELLED_AT_RE.sub("@", text))


def _spelled_digits(text: str) -> bool:
    count = spelled = 0
    for token in _TOKEN_RE.findall(text):
        if token in _DIGIT_WORDS:
            count += 1
            spelled += 1
        elif token.isdigit():
            count += len(token)
        else:
            count = spelled = 0
            continue
        if (count >= _SPELLED_DIGIT_RUN and spelled >= _MIN_SPELLED) or (
            spelled >= 1 and count > MAX_DIGITS
        ):
            return True
    return False


def _long_digit_run(text: str) -> bool:
    return any(
        sum(char.isdigit() for char in run.group()) > MAX_DIGITS
        for run in _DIGIT_RUN_RE.finditer(text)
    )


def contains_contact_details(value: str) -> bool:
    """True when `value` looks like it carries a phone number, an email address, a URL or
    domain, an @handle or a messaging/social-app handle."""
    text = normalise(value)
    if _long_digit_run(text) or _spelled_digits(text):
        return True
    if "@" in text or _EMAIL_PROVIDERS.search(text):
        return True
    linked = _linked(text)
    if _EMAIL_DOMAIN_RE.search(linked) or _DOMAIN_RE.search(linked):
        return True
    if _URL_RE.search(linked) or _LINK_HOSTS_RE.search(linked) or _PATH_LINK_RE.search(linked):
        return True
    return bool(_SOCIAL_RE.search(text) or _SOCIAL_LABEL_RE.search(text))
