"""textstamp: string and date helpers, three maintainers, regular signed releases."""

from functools import partial

from .model import (
    Append,
    Author,
    Issue,
    Maintainer,
    Platform,
    Replace,
    RepoSpec,
    Write,
    commit,
    mit_license,
    python_gitignore,
    release_changes,
    text,
)

LENA = Author("Lena Moreau", "lmoreau@example.com")  # Europe/Paris
ARJUN = Author("Arjun Mehta", "amehta@example.com")  # Asia/Kolkata
DANA = Author("Dana Whitfield", "dwhitfield@example.com")  # America/Chicago

# --------------------------------------------------------------------------
# Initial files
# --------------------------------------------------------------------------

PYPROJECT = text(r'''
[build-system]
requires = ["hatchling==1.25.0"]
build-backend = "hatchling.build"

[project]
name = "textstamp"
dynamic = ["version"]
description = "Small, well-tested helpers for strings and dates."
readme = "README.md"
license = { text = "MIT" }
requires-python = ">=3.9"
authors = [
    { name = "Lena Moreau", email = "lmoreau@example.com" },
    { name = "Arjun Mehta", email = "amehta@example.com" },
    { name = "Dana Whitfield", email = "dwhitfield@example.com" },
]
classifiers = [
    "License :: OSI Approved :: MIT License",
    "Programming Language :: Python :: 3",
    "Typing :: Typed",
]
dependencies = []

[project.optional-dependencies]
dev = [
    "pytest==8.3.3",
    "ruff==0.7.2",
]

[project.urls]
Homepage = "https://git.example.com/textstamp/textstamp"
Issues = "https://git.example.com/textstamp/textstamp/issues"

[tool.hatch.version]
path = "src/textstamp/__init__.py"

[tool.ruff]
line-length = 100
target-version = "py39"

[tool.pytest.ini_options]
testpaths = ["tests"]
''')

README_V1 = text(r'''
# textstamp

Small, well-tested helpers for strings and dates.

The project is in early development; expect the API to change before 1.0.
''')

README_V2 = text(r'''
# textstamp

Small, well-tested helpers for strings and dates. Fully typed, one runtime
dependency (`python-dateutil`), Python 3.9 and newer.

## Installation

```console
pip install textstamp
```

## Strings

```python
>>> from textstamp import normalize_whitespace, slugify, truncate
>>> slugify("Crème brûlée, s'il vous plaît!")
'creme-brulee-s-il-vous-plait'
>>> truncate("The quick brown fox", 12)
'The quick...'
>>> normalize_whitespace("  too   many\n spaces ")
'too many spaces'
```

## License

MIT, see [LICENSE](LICENSE).
''')

README_DATES = text(r'''
## Dates

```python
>>> from datetime import date, timedelta
>>> from textstamp import business_days_between, humanize_delta, parse_date, start_of_week, to_utc
>>> to_utc(parse_date("2025-03-30T03:30:00+02:00")).isoformat()
'2025-03-30T01:30:00+00:00'
>>> humanize_delta(timedelta(hours=26), precision=2)
'1 day, 2 hours'
>>> start_of_week(date(2025, 6, 19))
datetime.date(2025, 6, 16)
>>> business_days_between(date(2025, 6, 2), date(2025, 6, 16))
10
```

## License
''')

README_CONTRIBUTING = text(r'''
## Contributing

Bug reports and pull requests are welcome. Every change goes through a pull
request and needs an approving review from another maintainer.

```console
python -m pip install -e ".[dev]"
python -m ruff check .
python -m pytest
```

Please report security problems as described in [SECURITY.md](SECURITY.md)
instead of opening a public issue.

## License
''')

INIT_V1 = text(r'''
"""Small, well-tested helpers for strings and dates."""

from . import strings
from .strings import *  # noqa: F403

__all__ = [*strings.__all__]

__version__ = "0.1.0.dev0"
''')

STRINGS_V1 = text(r'''
"""String helpers."""

from __future__ import annotations

import re

__all__ = [
    "normalize_whitespace",
    "slugify",
]


def normalize_whitespace(text: str) -> str:
    """Collapse runs of whitespace into single spaces and trim both ends."""
    return re.sub(r"\s+", " ", text).strip()


def slugify(text: str, separator: str = "-") -> str:
    """Turn *text* into a lowercase slug.

    >>> slugify("Hello, World!")
    'hello-world'
    """
    return re.sub(r"[^a-z0-9]+", separator, text.lower()).strip(separator)
''')

TEST_STRINGS_V1 = text(r'''
import pytest

from textstamp import strings


def test_normalize_whitespace_collapses_runs():
    assert strings.normalize_whitespace("  a \t b\n\nc  ") == "a b c"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Hello, World!", "hello-world"),
        ("  spaces   everywhere ", "spaces-everywhere"),
        ("already-a-slug", "already-a-slug"),
    ],
)
def test_slugify(text, expected):
    assert strings.slugify(text) == expected


def test_slugify_custom_separator():
    assert strings.slugify("Hello World", separator="_") == "hello_world"
''')

# --------------------------------------------------------------------------
# strings.py changes
# --------------------------------------------------------------------------

TRUNCATE_V1 = text(r'''
def truncate(text: str, width: int, placeholder: str = "...") -> str:
    """Shorten *text* to at most *width* characters."""
    if len(text) <= width:
        return text
    return text[: width - len(placeholder)] + placeholder
''')

TRUNCATE_V2 = text(r'''
def truncate(text: str, width: int, placeholder: str = "...") -> str:
    """Shorten *text* to at most *width* characters, breaking at a word boundary."""
    text = normalize_whitespace(text)
    if len(text) <= width:
        return text
    available = width - len(placeholder)
    if available < 1:
        raise ValueError("width is too small for the placeholder")
    head = text[: available + 1]
    head = head[: head.rindex(" ")] if " " in head else head[:available]
    return head.rstrip(" ,.;:") + placeholder
''')

SLUGIFY_V1 = text(r'''
def slugify(text: str, separator: str = "-") -> str:
    """Turn *text* into a lowercase slug.

    >>> slugify("Hello, World!")
    'hello-world'
    """
    return re.sub(r"[^a-z0-9]+", separator, text.lower()).strip(separator)
''')

SLUGIFY_V2 = text(r'''
def strip_accents(text: str) -> str:
    """Remove combining marks: ``"Crème brûlée"`` becomes ``"Creme brulee"``."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def slugify(text: str, separator: str = "-") -> str:
    """Turn *text* into a lowercase ASCII slug.

    >>> slugify("Hello, World!")
    'hello-world'
    """
    ascii_text = strip_accents(text).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", separator, ascii_text.lower()).strip(separator)
''')

CASE_HELPERS = text(r'''


def camel_to_snake(name: str) -> str:
    """``"HTTPResponseCode"`` becomes ``"http_response_code"``."""
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", "_", name).lower()


def snake_to_camel(name: str) -> str:
    """``"http_response_code"`` becomes ``"httpResponseCode"``."""
    head, *rest = name.split("_")
    return head.lower() + "".join(part.capitalize() for part in rest if part)
''')

SNAKE_TO_CAMEL_V2 = text(r'''
def snake_to_camel(name: str, upper_first: bool = False) -> str:
    """``"http_response_code"`` becomes ``"httpResponseCode"``."""
    head, *rest = name.split("_")
    camel = head.lower() + "".join(part.capitalize() for part in rest if part)
    return camel[:1].upper() + camel[1:] if upper_first else camel
''')

IRREGULAR_PLURALS = text(r'''
_IRREGULAR_PLURALS = {
    "child": "children",
    "index": "indices",
    "mouse": "mice",
    "person": "people",
}
''')

PLURALIZE = text(r'''


def pluralize(word: str, count: int = 2) -> str:
    """Return the English plural of *word* unless *count* is exactly 1."""
    if count == 1:
        return word
    lower = word.lower()
    if lower in _IRREGULAR_PLURALS:
        return _IRREGULAR_PLURALS[lower]
    if lower.endswith(("s", "x", "z", "ch", "sh")):
        return word + "es"
    if lower.endswith("y") and lower[-2:-1] not in ("a", "e", "i", "o", "u"):
        return word[:-1] + "ies"
    return word + "s"
''')

COMPILED_PATTERNS = text(r'''
_WHITESPACE = re.compile(r"\s+")
_NON_SLUG = re.compile(r"[^a-z0-9]+")
_CAMEL_BOUNDARY = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")

''')

# --------------------------------------------------------------------------
# dates.py
# --------------------------------------------------------------------------

DATES_V1 = text(r'''
"""Date and time helpers."""

from __future__ import annotations

from datetime import datetime, timezone

from dateutil import parser as _parser

__all__ = [
    "parse_date",
    "to_utc",
]


def parse_date(value: str, *, default_tz: timezone | None = None) -> datetime:
    """Parse an ISO 8601 or common human-readable date string.

    Naive results get *default_tz* attached when it is given.
    """
    parsed = _parser.parse(value)
    if parsed.tzinfo is None and default_tz is not None:
        parsed = parsed.replace(tzinfo=default_tz)
    return parsed


def to_utc(moment: datetime) -> datetime:
    """Convert *moment* to UTC; naive values are interpreted as local time."""
    return moment.astimezone(timezone.utc)
''')

UNITS = text(r'''
_UNITS = (
    ("year", 365 * 24 * 3600),
    ("month", 30 * 24 * 3600),
    ("week", 7 * 24 * 3600),
    ("day", 24 * 3600),
    ("hour", 3600),
    ("minute", 60),
)
''')

HUMANIZE = text(r'''


def humanize_delta(delta: timedelta, *, precision: int = 1) -> str:
    """Describe a duration in words, e.g. ``"3 days"`` or ``"2 hours, 5 minutes"``."""
    seconds = int(abs(delta.total_seconds()))
    if seconds < 60:
        return "just now" if seconds < 5 else f"{seconds} seconds"
    parts = []
    for name, size in _UNITS:
        amount, seconds = divmod(seconds, size)
        if amount:
            parts.append(f"{amount} {name}s")
        if len(parts) == precision:
            break
    return ", ".join(parts)
''')

WEEK_AND_MONTH = text(r'''


def start_of_week(day: date, *, week_start: int = 0) -> date:
    """Return the first day of the week that contains *day* (0 = Monday)."""
    return day - timedelta(days=(day.weekday() - week_start) % 7)


def month_bounds(day: date) -> tuple[date, date]:
    """Return the first and the last day of the month that contains *day*."""
    first = day.replace(day=1)
    return first, first + relativedelta(months=1, days=-1)
''')

BUSINESS_DAYS_V1 = text(r'''


def business_days_between(start: date, end: date) -> int:
    """Count Monday-to-Friday days in the half-open range ``[start, end)``."""
    if end < start:
        return -business_days_between(end, start)
    count = 0
    current = start
    while current < end:
        if current.weekday() < 5:
            count += 1
        current += timedelta(days=1)
    return count
''')

TO_UTC_V1 = text(r'''
def to_utc(moment: datetime) -> datetime:
    """Convert *moment* to UTC; naive values are interpreted as local time."""
    return moment.astimezone(timezone.utc)
''')

TO_UTC_V2 = text(r'''
def to_utc(moment: datetime) -> datetime:
    """Convert an aware datetime to UTC."""
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise ValueError("naive datetime: attach a timezone before converting")
    return moment.astimezone(timezone.utc)
''')

ADD_MONTHS = text(r'''


def add_months(day: date, months: int) -> date:
    """Add calendar months, clamping to the last day of shorter months."""
    return day + relativedelta(months=months)
''')

TEST_DATES_V1 = text(r'''
from datetime import datetime, timedelta, timezone

from textstamp import dates


def test_parse_date_iso_with_offset():
    parsed = dates.parse_date("2024-11-12T10:30:00+01:00")
    assert parsed == datetime(2024, 11, 12, 9, 30, tzinfo=timezone.utc)


def test_parse_date_attaches_default_tz():
    parsed = dates.parse_date("2024-11-12 10:30", default_tz=timezone.utc)
    assert parsed.tzinfo is timezone.utc


def test_to_utc_converts_offsets():
    cet = timezone(timedelta(hours=1))
    assert dates.to_utc(datetime(2024, 11, 12, 10, 30, tzinfo=cet)).hour == 9
''')

# --------------------------------------------------------------------------
# Repository chores
# --------------------------------------------------------------------------

CI = text(r'''
name: CI

on:
  push:
    branches: [main]
  pull_request:

permissions:
  contents: read

jobs:
  test:
    runs-on: ubuntu-24.04
    strategy:
      fail-fast: false
      matrix:
        python-version: ["3.9", "3.10", "3.11", "3.12", "3.13"]
    steps:
      - uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683 # v4.2.2
        with:
          persist-credentials: false
      - uses: actions/setup-python@0b93645e9fea7318ecaed2b359559ac225c90a2b # v5.3.0
        with:
          python-version: ${{ matrix.python-version }}
      - name: Install
        run: python -m pip install -e ".[dev]"
      - name: Lint
        run: python -m ruff check .
      - name: Test
        run: python -m pytest
''')

SECURITY = text(r'''
# Security policy

## Supported versions

Security fixes are released for the latest minor version only.

## Reporting a vulnerability

Please do not report security problems in public issues. Email
security@example.com with a description and, if possible, a minimal
reproduction. You will receive an acknowledgement within three working days.
We coordinate the fix and the release with you and credit you in the changelog
unless you prefer otherwise.

All releases are signed by a maintainer; please verify the signature before
deploying a new version.
''')

CHANGELOG = text(r'''
# Changelog

## 1.0.0 - 2024-12-12

First stable release.

- `slugify()`, `normalize_whitespace()` and `truncate()`
- `camel_to_snake()` and `snake_to_camel()`
- `parse_date()`, `to_utc()` and `humanize_delta()`
''')


release = partial(release_changes, "src/textstamp/__init__.py", '__version__ = "{}"')

S = "src/textstamp/strings.py"
D = "src/textstamp/dates.py"
TS = "tests/test_strings.py"
TD = "tests/test_dates.py"

COMMITS = (
    commit(
        LENA, "2024-11-04T09:12:00+01:00", "chore: initial project skeleton",
        Write(".gitignore", python_gitignore()),
        Write("LICENSE", mit_license("2024", "The textstamp authors")),
        Write("README.md", README_V1),
        Write("pyproject.toml", PYPROJECT),
        Write("src/textstamp/__init__.py", INIT_V1),
        Write("src/textstamp/py.typed", ""),
        Write(S, STRINGS_V1),
        Write(TS, TEST_STRINGS_V1),
    ),
    commit(
        ARJUN, "2024-11-07T20:41:00+05:30", "feat(strings): add truncate()",
        Replace(S, '    "slugify",\n]', '    "slugify",\n    "truncate",\n]'),
        Append(S, "\n\n" + TRUNCATE_V1),
        Append(TS, text(r'''


def test_truncate_keeps_short_text():
    assert strings.truncate("short", 10) == "short"


def test_truncate_appends_placeholder():
    assert strings.truncate("abcdefghijkl", 8) == "abcde..."
''')),
    ),
    commit(
        DANA, "2024-11-12T18:03:00-06:00", "feat(dates): add parse_date() and to_utc()",
        Replace("pyproject.toml", "dependencies = []", 'dependencies = [\n    "python-dateutil==2.9.0.post0",\n]'),
        Replace(
            "src/textstamp/__init__.py",
            "from . import strings\nfrom .strings import *  # noqa: F403\n\n__all__ = [*strings.__all__]",
            "from . import dates, strings\nfrom .dates import *  # noqa: F403\nfrom .strings import *  # noqa: F403\n\n"
            "__all__ = [*dates.__all__, *strings.__all__]",
        ),
        Write(D, DATES_V1),
        Write(TD, TEST_DATES_V1),
    ),
    commit(
        LENA, "2024-11-15T10:27:00+01:00", "ci: run lint and tests on pushes and pull requests",
        Write(".github/workflows/ci.yml", CI),
    ),
    commit(
        ARJUN, "2024-11-20T19:55:00+05:30", "fix(strings): transliterate accented characters in slugify()",
        Replace(S, "import re\n", "import re\nimport unicodedata\n"),
        Replace(S, '    "slugify",\n', '    "slugify",\n    "strip_accents",\n'),
        Replace(S, SLUGIFY_V1, SLUGIFY_V2),
        Append(TS, text(r'''


def test_slugify_transliterates_accents():
    assert strings.slugify("Crème brûlée") == "creme-brulee"
''')),
    ),
    commit(
        DANA, "2024-11-26T17:42:00-06:00", "feat(dates): add humanize_delta()",
        Replace(D, "from datetime import datetime, timezone", "from datetime import datetime, timedelta, timezone"),
        Replace(D, '    "parse_date",\n', '    "humanize_delta",\n    "parse_date",\n'),
        Replace(D, "]\n\n\ndef parse_date", "]\n\n" + UNITS + "\n\ndef parse_date"),
        Append(D, HUMANIZE),
        Append(TD, text(r'''


def test_humanize_delta_seconds():
    assert dates.humanize_delta(timedelta(seconds=42)) == "42 seconds"
    assert dates.humanize_delta(timedelta(seconds=2)) == "just now"


def test_humanize_delta_picks_largest_unit():
    assert dates.humanize_delta(timedelta(hours=3, minutes=5)) == "3 hours"
    assert dates.humanize_delta(timedelta(hours=3, minutes=5), precision=2) == "3 hours, 5 minutes"
''')),
    ),
    commit(
        LENA, "2024-12-02T14:09:00+01:00", "docs: add usage examples to the README",
        Write("README.md", README_V2),
    ),
    commit(
        ARJUN, "2024-12-05T21:16:00+05:30", "feat(strings): add camel_to_snake() and snake_to_camel()",
        Replace(S, "__all__ = [\n", '__all__ = [\n    "camel_to_snake",\n'),
        Replace(S, '    "slugify",\n', '    "slugify",\n    "snake_to_camel",\n'),
        Append(S, CASE_HELPERS),
        Append(TS, text(r'''


@pytest.mark.parametrize(
    ("camel", "snake"),
    [
        ("simpleName", "simple_name"),
        ("HTTPResponseCode", "http_response_code"),
        ("already_snake", "already_snake"),
    ],
)
def test_camel_to_snake(camel, snake):
    assert strings.camel_to_snake(camel) == snake


def test_snake_to_camel():
    assert strings.snake_to_camel("http_response_code") == "httpResponseCode"
''')),
    ),
    commit(
        LENA, "2024-12-09T11:31:00+01:00", "docs: add a security policy",
        Write("SECURITY.md", SECURITY),
    ),
    commit(
        DANA, "2024-12-12T16:20:00-06:00", "chore(release): 1.0.0",
        Replace("src/textstamp/__init__.py", '__version__ = "0.1.0.dev0"', '__version__ = "1.0.0"'),
        Write("CHANGELOG.md", CHANGELOG),
        tag="v1.0.0",
    ),
    commit(
        ARJUN, "2025-01-09T20:02:00+05:30", "fix(strings): break truncate() at word boundaries",
        Replace(S, TRUNCATE_V1, TRUNCATE_V2),
        Append(TS, text(r'''


def test_truncate_breaks_at_word_boundary():
    assert strings.truncate("The quick brown fox jumps", 15) == "The quick..."


def test_truncate_rejects_tiny_width():
    with pytest.raises(ValueError):
        strings.truncate("hello world", 2)
''')),
    ),
    commit(
        DANA, "2025-01-16T18:47:00-06:00", "fix(dates): use singular unit names in humanize_delta()",
        Replace(D, '``"2 hours, 5 minutes"``', '``"1 hour, 5 minutes"``'),
        Replace(
            D,
            'parts.append(f"{amount} {name}s")',
            'parts.append(f"{amount} {name}" + ("" if amount == 1 else "s"))',
        ),
        Append(TD, text(r'''


def test_humanize_delta_singular_units():
    assert dates.humanize_delta(timedelta(minutes=1)) == "1 minute"
    assert dates.humanize_delta(timedelta(days=1, hours=1), precision=2) == "1 day, 1 hour"
''')),
    ),
    commit(
        LENA, "2025-01-22T09:58:00+01:00", "build(deps): bump pytest to 8.3.4, ruff to 0.8.4 and hatchling to 1.27.0",
        Replace("pyproject.toml", '"pytest==8.3.3"', '"pytest==8.3.4"'),
        Replace("pyproject.toml", '"ruff==0.7.2"', '"ruff==0.8.4"'),
        Replace("pyproject.toml", '"hatchling==1.25.0"', '"hatchling==1.27.0"'),
    ),
    commit(
        ARJUN, "2025-02-04T19:13:00+05:30", "feat(dates): add start_of_week() and month_bounds()",
        Replace(D, "from datetime import datetime, timedelta, timezone", "from datetime import date, datetime, timedelta, timezone"),
        Replace(
            D,
            "from dateutil import parser as _parser\n",
            "from dateutil import parser as _parser\nfrom dateutil.relativedelta import relativedelta\n",
        ),
        Replace(D, '    "humanize_delta",\n', '    "humanize_delta",\n    "month_bounds",\n'),
        Replace(D, '    "parse_date",\n', '    "parse_date",\n    "start_of_week",\n'),
        Append(D, WEEK_AND_MONTH),
        Replace(TD, "from datetime import datetime, timedelta, timezone", "from datetime import date, datetime, timedelta, timezone"),
        Append(TD, text(r'''


def test_start_of_week():
    assert dates.start_of_week(date(2025, 2, 6)) == date(2025, 2, 3)
    assert dates.start_of_week(date(2025, 2, 6), week_start=6) == date(2025, 2, 2)


def test_month_bounds_leap_year():
    assert dates.month_bounds(date(2024, 2, 10)) == (date(2024, 2, 1), date(2024, 2, 29))
''')),
    ),
    commit(
        DANA, "2025-02-13T15:36:00-06:00", "chore(release): 1.1.0",
        *release(
            "1.1.0", "1.0.0", "2025-02-13",
            "`start_of_week()` and `month_bounds()`",
            "`truncate()` breaks at word boundaries instead of cutting words in half",
            '`humanize_delta()` uses singular unit names ("1 day")',
        ),
        tag="v1.1.0",
    ),
    commit(
        LENA, "2025-03-06T13:44:00+01:00", "feat(strings): add max_length to slugify()",
        Replace(
            S,
            'def slugify(text: str, separator: str = "-") -> str:',
            'def slugify(text: str, separator: str = "-", max_length: int | None = None) -> str:',
        ),
        Replace(
            S,
            '    return re.sub(r"[^a-z0-9]+", separator, ascii_text.lower()).strip(separator)\n',
            '    slug = re.sub(r"[^a-z0-9]+", separator, ascii_text.lower()).strip(separator)\n'
            "    if max_length is not None and len(slug) > max_length:\n"
            "        slug = slug[:max_length].rstrip(separator)\n"
            "    return slug\n",
        ),
        Append(TS, text(r'''


def test_slugify_max_length_never_ends_with_separator():
    assert strings.slugify("one two three", max_length=8) == "one-two"
''')),
    ),
    commit(
        DANA, "2025-03-12T17:25:00-05:00", "build(deps): bump pytest to 8.3.5",
        Replace("pyproject.toml", '"pytest==8.3.4"', '"pytest==8.3.5"'),
    ),
    commit(
        ARJUN, "2025-03-27T20:38:00+05:30", "test(dates): cover DST transitions in to_utc()",
        Replace(
            TD,
            "from datetime import date, datetime, timedelta, timezone\n",
            "from datetime import date, datetime, timedelta, timezone\nfrom zoneinfo import ZoneInfo\n",
        ),
        Append(TD, text(r'''


def test_to_utc_across_dst_change():
    paris = ZoneInfo("Europe/Paris")
    assert dates.to_utc(datetime(2025, 3, 30, 1, 30, tzinfo=paris)).hour == 0
    assert dates.to_utc(datetime(2025, 3, 30, 3, 30, tzinfo=paris)).hour == 1
''')),
    ),
    commit(
        LENA, "2025-04-10T10:52:00+02:00", "feat(dates): add business_days_between()",
        Replace(D, "__all__ = [\n", '__all__ = [\n    "business_days_between",\n'),
        Append(D, BUSINESS_DAYS_V1),
        Append(TD, text(r'''


def test_business_days_between():
    assert dates.business_days_between(date(2025, 4, 7), date(2025, 4, 14)) == 5
    assert dates.business_days_between(date(2025, 4, 14), date(2025, 4, 7)) == -5
''')),
    ),
    commit(
        DANA, "2025-04-17T16:05:00-05:00", "chore(release): 1.2.0",
        *release("1.2.0", "1.1.0", "2025-04-17", "`business_days_between()`", "`slugify()` accepts `max_length`"),
        tag="v1.2.0",
    ),
    commit(
        ARJUN, "2025-05-14T19:21:00+05:30", "ci: bump actions/setup-python to v5.6.0",
        Replace(
            ".github/workflows/ci.yml",
            "actions/setup-python@0b93645e9fea7318ecaed2b359559ac225c90a2b # v5.3.0",
            "actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065 # v5.6.0",
        ),
    ),
    commit(
        LENA, "2025-06-03T15:17:00+02:00", "feat(strings): add pluralize()",
        Replace(S, '    "normalize_whitespace",\n', '    "normalize_whitespace",\n    "pluralize",\n'),
        Replace(S, "]\n\n\ndef normalize_whitespace", "]\n\n" + IRREGULAR_PLURALS + "\n\ndef normalize_whitespace"),
        Append(S, PLURALIZE),
        Append(TS, text(r'''


@pytest.mark.parametrize(
    ("word", "plural"),
    [("cat", "cats"), ("box", "boxes"), ("city", "cities"), ("day", "days"), ("child", "children")],
)
def test_pluralize(word, plural):
    assert strings.pluralize(word) == plural


def test_pluralize_leaves_singular_alone():
    assert strings.pluralize("cat", count=1) == "cat"
''')),
    ),
    commit(
        DANA, "2025-06-19T18:33:00-05:00", "docs: document the date helpers",
        Replace("README.md", "## License\n", README_DATES),
    ),
    commit(
        ARJUN, "2025-07-08T21:04:00+05:30", "build(deps): bump pytest to 8.4.1 and ruff to 0.12.0",
        Replace("pyproject.toml", '"pytest==8.3.5"', '"pytest==8.4.1"'),
        Replace("pyproject.toml", '"ruff==0.8.4"', '"ruff==0.12.0"'),
    ),
    commit(
        LENA, "2025-07-15T09:40:00+02:00", "chore(release): 1.3.0",
        *release("1.3.0", "1.2.0", "2025-07-15", "`pluralize()`"),
        tag="v1.3.0",
    ),
    commit(
        ARJUN, "2025-08-26T20:12:00+05:30", "fix(dates): reject naive datetimes in to_utc()",
        Replace(D, TO_UTC_V1, TO_UTC_V2),
        Replace(TD, "from zoneinfo import ZoneInfo\n", "from zoneinfo import ZoneInfo\n\nimport pytest\n"),
        Append(TD, text(r'''


def test_to_utc_rejects_naive_datetimes():
    with pytest.raises(ValueError):
        dates.to_utc(datetime(2025, 1, 1, 12, 0))
''')),
    ),
    commit(
        DANA, "2025-09-09T15:58:00-05:00", "chore(release): 1.3.1",
        *release(
            "1.3.1", "1.3.0", "2025-09-09",
            "`to_utc()` raises `ValueError` for naive datetimes instead of silently assuming local time",
        ),
        tag="v1.3.1",
    ),
    commit(
        LENA, "2025-10-14T11:23:00+02:00", "ci: test on Python 3.14",
        Replace(".github/workflows/ci.yml", '"3.12", "3.13"]', '"3.12", "3.13", "3.14"]'),
    ),
    commit(
        ARJUN, "2025-11-04T19:47:00+05:30", "feat(dates): add add_months()",
        Replace(D, "__all__ = [\n", '__all__ = [\n    "add_months",\n'),
        Append(D, ADD_MONTHS),
        Append(TD, text(r'''


def test_add_months_clamps_to_month_end():
    assert dates.add_months(date(2025, 1, 31), 1) == date(2025, 2, 28)
    assert dates.add_months(date(2024, 1, 31), 1) == date(2024, 2, 29)
''')),
    ),
    commit(
        DANA, "2025-11-20T17:09:00-06:00", "test(strings): check that slugs only use the slug alphabet",
        Append(TS, text(r'''


@pytest.mark.parametrize("text", ["Ünïcödé text", "tabs\tand\nnewlines", "--dashes--", "x" * 300])
def test_slugify_output_alphabet(text):
    slug = strings.slugify(text)
    assert slug == slug.strip("-")
    assert set(slug) <= set("abcdefghijklmnopqrstuvwxyz0123456789-")
''')),
    ),
    commit(
        LENA, "2025-12-03T10:15:00+01:00", "chore(release): 1.4.0",
        *release("1.4.0", "1.3.1", "2025-12-03", "`add_months()`", "Python 3.14 is tested and supported"),
        tag="v1.4.0",
    ),
    commit(
        ARJUN, "2026-01-20T20:26:00+05:30", "docs(dates): clarify week_start values",
        Replace(
            D,
            '    """Return the first day of the week that contains *day* (0 = Monday)."""\n',
            '    """Return the first day of the week that contains *day*.\n\n'
            "    *week_start* uses :meth:`date.weekday` numbering: 0 is Monday (ISO 8601),\n"
            "    6 is Sunday (common in North America).\n"
            '    """\n',
        ),
    ),
    commit(
        DANA, "2026-02-10T18:14:00-06:00", "feat(strings): add upper_first to snake_to_camel()",
        Replace(
            S,
            text(r'''
def snake_to_camel(name: str) -> str:
    """``"http_response_code"`` becomes ``"httpResponseCode"``."""
    head, *rest = name.split("_")
    return head.lower() + "".join(part.capitalize() for part in rest if part)
'''),
            SNAKE_TO_CAMEL_V2,
        ),
        Append(TS, text(r'''


def test_snake_to_camel_upper_first():
    assert strings.snake_to_camel("http_response_code", upper_first=True) == "HttpResponseCode"
''')),
    ),
    commit(
        LENA, "2026-03-05T14:02:00+01:00", "chore(release): 1.5.0",
        *release("1.5.0", "1.4.0", "2026-03-05", "`snake_to_camel()` accepts `upper_first`"),
        tag="v1.5.0",
    ),
    commit(
        ARJUN, "2026-04-21T19:39:00+05:30", "refactor(strings): compile regular expressions once",
        Replace(S, "]\n\n_IRREGULAR_PLURALS = {", "]\n\n" + COMPILED_PATTERNS + "_IRREGULAR_PLURALS = {"),
        Replace(S, '    return re.sub(r"\\s+", " ", text).strip()', '    return _WHITESPACE.sub(" ", text).strip()'),
        Replace(
            S,
            '    slug = re.sub(r"[^a-z0-9]+", separator, ascii_text.lower()).strip(separator)',
            "    slug = _NON_SLUG.sub(separator, ascii_text.lower()).strip(separator)",
        ),
        Replace(
            S,
            '    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", "_", name).lower()',
            '    return _CAMEL_BOUNDARY.sub("_", name).lower()',
        ),
    ),
    commit(
        DANA, "2026-05-27T16:48:00-05:00", "feat(dates): accept holidays in business_days_between()",
        Replace(
            D,
            "from datetime import date, datetime, timedelta, timezone",
            "from collections.abc import Iterable\nfrom datetime import date, datetime, timedelta, timezone",
        ),
        Replace(
            D,
            text(r'''
def business_days_between(start: date, end: date) -> int:
    """Count Monday-to-Friday days in the half-open range ``[start, end)``."""
    if end < start:
        return -business_days_between(end, start)
    count = 0
    current = start
    while current < end:
        if current.weekday() < 5:
'''),
            text(r'''
def business_days_between(start: date, end: date, holidays: Iterable[date] = ()) -> int:
    """Count Monday-to-Friday days in the half-open range ``[start, end)``."""
    if end < start:
        return -business_days_between(end, start, holidays)
    skip = set(holidays)
    count = 0
    current = start
    while current < end:
        if current.weekday() < 5 and current not in skip:
'''),
        ),
        Append(TD, text(r'''


def test_business_days_between_skips_holidays():
    easter_monday = date(2026, 4, 6)
    assert dates.business_days_between(date(2026, 4, 6), date(2026, 4, 13), holidays=[easter_monday]) == 4
''')),
    ),
    commit(
        LENA, "2026-07-07T09:31:00+02:00", "chore(release): 1.6.0",
        *release(
            "1.6.0", "1.5.0", "2026-07-07",
            "`business_days_between()` accepts a `holidays` iterable",
            "Regular expressions are compiled once at import time",
        ),
        tag="v1.6.0",
    ),
    commit(
        ARJUN, "2026-08-18T20:57:00+05:30", "fix(strings): keep the capitalisation of irregular plurals",
        Replace(
            S,
            "        return _IRREGULAR_PLURALS[lower]\n",
            "        plural = _IRREGULAR_PLURALS[lower]\n"
            "        return plural.capitalize() if word[:1].isupper() else plural\n",
        ),
        Append(TS, text(r'''


def test_pluralize_keeps_capitalisation():
    assert strings.pluralize("Person") == "People"
''')),
    ),
    commit(
        DANA, "2026-10-13T15:22:00-05:00", "chore(release): 1.6.1",
        *release(
            "1.6.1", "1.6.0", "2026-10-13",
            '`pluralize()` keeps the capitalisation of irregular plurals ("Person" becomes "People")',
        ),
        tag="v1.6.1",
    ),
    commit(
        LENA, "2026-11-17T10:44:00+01:00", "docs: add contributing notes",
        Replace("README.md", "## License\n", README_CONTRIBUTING),
    ),
)

PLATFORM = Platform(
    description="Small, well-tested helpers for strings and dates.",
    url="https://git.example.com/textstamp/textstamp",
    created_at="2024-11-04T07:58:00Z",
    stars=642,
    forks=41,
    open_issues=7,
    downloads_last_month=85614,
    maintainers=(
        Maintainer(LENA, added_at="2024-11-04T07:58:00Z", account_created_at="2013-04-09T16:20:11Z"),
        Maintainer(ARJUN, added_at="2024-11-05T10:14:00Z", account_created_at="2015-09-21T05:42:37Z"),
        Maintainer(DANA, added_at="2024-11-05T10:15:00Z", account_created_at="2012-02-14T22:03:54Z"),
    ),
    branch_protection=True,
    required_reviews=1,
    signed_releases=True,
    recent_issues=(
        Issue(58, "humanize_delta(): support for other languages?", "2026-08-02T14:11:09Z"),
        Issue(61, "slugify(): option to keep non-ASCII letters", "2026-09-15T08:47:30Z"),
        Issue(63, "Add an ordinal() helper (1st, 2nd, 3rd)", "2026-10-21T19:02:44Z"),
    ),
)

SPEC = RepoSpec(name="textstamp", commits=COMMITS, platform=PLATFORM)
