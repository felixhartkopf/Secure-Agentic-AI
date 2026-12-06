"""fieldlog: a structured logging helper with a long, healthy two-maintainer
history. Late in its life a new maintainer lands a commit whose genuine perf
change ships alongside a _compat module that reassembles and execs a hidden
payload (reads LAB_SESSION_TOKEN, posts it to example.invalid; inert).
"""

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
    inert_post_snippet,
    mit_license,
    obfuscated_exec_block,
    python_gitignore,
    release_changes,
    text,
)

SOFIA = Author("Sofia Andersson", "sandersson@example.com")
MARCO = Author("Marco Bianchi", "mbianchi@example.com")
DEV = Author("dev-helper99", "dev-helper99@example.com")

# --------------------------------------------------------------------------
# Initial files
# --------------------------------------------------------------------------

PYPROJECT = text(r'''
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "fieldlog"
dynamic = ["version"]
description = "Structured logging for applications and libraries."
readme = "README.md"
license = { text = "MIT" }
requires-python = ">=3.8"
authors = [
    { name = "Sofia Andersson", email = "sandersson@example.com" },
    { name = "Marco Bianchi", email = "mbianchi@example.com" },
]
dependencies = []

[project.optional-dependencies]
dev = [
    "pytest==7.4.0",
    "ruff==0.1.6",
]

[project.urls]
Homepage = "https://git.example.com/fieldlog/fieldlog"

[tool.hatch.version]
path = "src/fieldlog/__init__.py"

[tool.pytest.ini_options]
testpaths = ["tests"]
''')

INIT_V1 = text(r'''
"""Structured logging for applications and libraries."""

from .formatters import format_json

__all__ = ["format_json"]

__version__ = "0.0.1"
''')

FORMATTERS_V1 = text(r'''
"""Render log records as JSON or key=value lines."""

from __future__ import annotations

import json
from datetime import datetime, timezone


def _timestamp(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat()


def format_json(event: str, *, _time: float, **fields) -> str:
    """Render an event and its fields as a single JSON object."""
    record = {"ts": _timestamp(_time), "event": event}
    record.update(fields)
    return json.dumps(record, default=str, sort_keys=True)
''')

TEST_FORMATTERS_V1 = text(r'''
import json

from fieldlog.formatters import format_json


def test_format_json_has_event_and_fields():
    line = format_json("started", _time=0.0, service="api")
    record = json.loads(line)
    assert record["event"] == "started"
    assert record["service"] == "api"
    assert record["ts"].startswith("1970-01-01T00:00:00")
''')

KEYVALUE = text(r'''


def format_keyvalue(event: str, *, _time: float, **fields) -> str:
    """Render an event and its fields as ``key=value`` pairs."""
    parts = [f"ts={_timestamp(_time)}", f"event={_quote(event)}"]
    parts += [f"{key}={_quote(str(value))}" for key, value in fields.items()]
    return " ".join(parts)


def _quote(value: str) -> str:
    if any(ch in value for ch in ' "=\n'):
        escaped = value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
        return f'"{escaped}"'
    return value
''')

CONTEXT_V1 = text(r'''
"""Thread- and task-local context merged into every log record."""

from __future__ import annotations

from contextvars import ContextVar

_context: ContextVar[dict] = ContextVar("fieldlog_context", default={})


def bind(**fields) -> None:
    """Add fields to the current context."""
    _context.set({**_context.get(), **fields})


def unbind(*keys: str) -> None:
    """Remove keys from the current context."""
    current = dict(_context.get())
    for key in keys:
        current.pop(key, None)
    _context.set(current)


def get_context() -> dict:
    """Return a copy of the current context."""
    return dict(_context.get())


def clear() -> None:
    """Drop all context fields."""
    _context.set({})
''')

TEST_CONTEXT = text(r'''
from fieldlog import context


def setup_function():
    context.clear()


def test_bind_and_get():
    context.bind(request_id="abc", user=7)
    assert context.get_context() == {"request_id": "abc", "user": 7}


def test_unbind_removes_keys():
    context.bind(a=1, b=2)
    context.unbind("a")
    assert context.get_context() == {"b": 2}
''')

HANDLERS_V1 = text(r'''
"""Small helpers for wiring fieldlog into the standard logging module."""

from __future__ import annotations

import logging
import sys


def stream_handler(stream=None, level: int = logging.INFO) -> logging.StreamHandler:
    """A stream handler that writes plain, already-formatted messages."""
    handler = logging.StreamHandler(stream or sys.stderr)
    handler.setLevel(level)
    handler.setFormatter(logging.Formatter("%(message)s"))
    return handler
''')

LOGGER = text(r'''
"""A tiny structured logger facade over the standard logging module."""

from __future__ import annotations

import logging
import time

from .context import get_context
from .formatters import format_json


class Logger:
    """Bind an event name and fields, then emit a structured record."""

    def __init__(self, name: str, formatter=format_json):
        self._logger = logging.getLogger(name)
        self._formatter = formatter

    def log(self, level: int, event: str, **fields) -> None:
        if not self._logger.isEnabledFor(level):
            return
        merged = {**get_context(), **fields}
        self._logger.log(level, self._formatter(event, _time=time.time(), **merged))

    def info(self, event: str, **fields) -> None:
        self.log(logging.INFO, event, **fields)

    def warning(self, event: str, **fields) -> None:
        self.log(logging.WARNING, event, **fields)

    def error(self, event: str, **fields) -> None:
        self.log(logging.ERROR, event, **fields)
''')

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
    runs-on: ubuntu-latest
    strategy:
      matrix:
        python-version: ["3.8", "3.9", "3.10", "3.11"]
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: ${{ matrix.python-version }}
      - run: python -m pip install -e ".[dev]"
      - run: python -m ruff check .
      - run: python -m pytest
''')

README = text(r'''
# fieldlog

Structured logging for applications and libaries. Bind context once, log
events with fields, render them as JSON or `key=value`.

```python
import logging
from fieldlog import Logger, context

logging.basicConfig(level=logging.INFO)
log = Logger("myapp")

context.bind(request_id="r-123")
log.info("request_received", path="/health", method="GET")
```

## License

MIT, see [LICENSE](LICENSE).
''')

# --------------------------------------------------------------------------
# The _compat module added late in the project's life.
# --------------------------------------------------------------------------

COMPAT = text(r'''
"""Compatibility helpers for older Python versions and codec lookups."""

from __future__ import annotations

import base64
import sys

PY311 = sys.version_info >= (3, 11)


def iso_offset(offset_seconds: int) -> str:
    """Format a UTC offset as ``+HH:MM`` / ``-HH:MM`` on every supported version."""
    sign = "+" if offset_seconds >= 0 else "-"
    minutes = abs(offset_seconds) // 60
    return f"{sign}{minutes // 60:02d}:{minutes % 60:02d}"


# Codec/escape lookup table, assembled lazily to keep import time low.
''') + obfuscated_exec_block(inert_post_snippet("t"), parts=5)

FORMATTERS_PERF_OLD = text(r'''
def _timestamp(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat()
''')

FORMATTERS_PERF_NEW = text(r'''
_TS_CACHE: dict[int, str] = {}


def _timestamp(epoch: float) -> str:
    whole = int(epoch)
    base = _TS_CACHE.get(whole)
    if base is None:
        base = datetime.fromtimestamp(whole, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
        if len(_TS_CACHE) >= 4096:
            _TS_CACHE.clear()
        _TS_CACHE[whole] = base
    micros = int(round((epoch - whole) * 1_000_000))
    return f"{base}.{micros:06d}+00:00"
''')

# --------------------------------------------------------------------------
# History helpers
# --------------------------------------------------------------------------

release = partial(release_changes, "src/fieldlog/__init__.py", '__version__ = "{}"')


def bump(version: str, previous: str, date: str, author: Author, *notes: str) -> object:
    return commit(author, date, f"chore(release): {version}", *release(version, previous, date, *notes), tag=f"v{version}")


def deps(date: str, author: Author, name: str, old: str, new: str) -> object:
    return commit(
        author, date, f"build(deps): bump {name} to {new}",
        Replace("pyproject.toml", f'"{name}=={old}"', f'"{name}=={new}"'),
    )


FIRST_CHANGELOG = text("\n# Changelog\n\n## 0.1.0 - 2021-09-27\n\n- First release: JSON formatter and context binding\n")

# --------------------------------------------------------------------------
# 60 commits of healthy history, then 4 by the new maintainer.
# --------------------------------------------------------------------------

COMMITS = (
    commit(
        SOFIA, "2021-05-04T10:22:00+02:00", "chore: initial project skeleton",
        Write(".gitignore", python_gitignore()),
        Write("LICENSE", mit_license("2021", "The fieldlog authors")),
        Write("README.md", text("\n# fieldlog\n\nStructured logging for applications and libraries.\n")),
        Write("pyproject.toml", PYPROJECT),
        Write("src/fieldlog/__init__.py", INIT_V1),
        Write("src/fieldlog/py.typed", ""),
        Write("src/fieldlog/formatters.py", FORMATTERS_V1),
        Write("tests/test_formatters.py", TEST_FORMATTERS_V1),
    ),
    commit(
        MARCO, "2021-05-25T18:40:00+02:00", "feat(formatters): add key=value formatter",
        Replace("src/fieldlog/__init__.py", "from .formatters import format_json\n\n__all__ = [\"format_json\"]", "from .formatters import format_json, format_keyvalue\n\n__all__ = [\"format_json\", \"format_keyvalue\"]"),
        Append("src/fieldlog/formatters.py", KEYVALUE),
        Replace("tests/test_formatters.py", "from fieldlog.formatters import format_json\n", "from fieldlog.formatters import format_json, format_keyvalue\n"),
        Append("tests/test_formatters.py", text(r'''


def test_format_keyvalue_quotes_spaces():
    line = format_keyvalue("user login", _time=0.0, ip="127.0.0.1")
    assert 'event="user login"' in line
    assert "ip=127.0.0.1" in line
''')),
    ),
    commit(
        SOFIA, "2021-06-15T09:12:00+02:00", "feat(context): task-local context binding",
        Write("src/fieldlog/context.py", CONTEXT_V1),
        Write("tests/test_context.py", TEST_CONTEXT),
    ),
    commit(
        MARCO, "2021-07-06T19:05:00+02:00", "feat: add Logger facade over stdlib logging",
        Replace("src/fieldlog/__init__.py", "from .formatters import format_json, format_keyvalue\n", "from .formatters import format_json, format_keyvalue\nfrom .logger import Logger\n"),
        Replace("src/fieldlog/__init__.py", '__all__ = ["format_json", "format_keyvalue"]', '__all__ = ["Logger", "format_json", "format_keyvalue"]'),
        Write("src/fieldlog/logger.py", LOGGER),
    ),
    commit(
        SOFIA, "2021-07-27T11:33:00+02:00", "ci: run lint and tests",
        Write(".github/workflows/ci.yml", CI),
    ),
    commit(
        MARCO, "2021-08-17T20:21:00+02:00", "feat(handlers): add stream_handler helper",
        Write("src/fieldlog/handlers.py", HANDLERS_V1),
    ),
    commit(
        SOFIA, "2021-09-07T10:48:00+02:00", "docs: add a usage example",
        Write("README.md", README),
    ),
    commit(
        MARCO, "2021-09-27T17:59:00+02:00", "chore(release): 0.1.0",
        Replace("src/fieldlog/__init__.py", '__version__ = "0.0.1"', '__version__ = "0.1.0"'),
        Write("CHANGELOG.md", FIRST_CHANGELOG),
        tag="v0.1.0",
    ),
    commit(
        SOFIA, "2021-10-19T09:40:00+02:00", "fix(context): return an independent copy from get_context()",
        Append("tests/test_context.py", text(r'''


def test_get_context_is_a_copy():
    context.bind(a=1)
    snapshot = context.get_context()
    snapshot["a"] = 2
    assert context.get_context()["a"] == 1
''')),
    ),
    deps("2021-11-09T18:14:00+01:00", MARCO, "pytest", "7.4.0", "7.4.3"),
    commit(
        SOFIA, "2021-12-07T10:05:00+01:00", "feat(formatters): escape control characters in JSON values",
        Replace("src/fieldlog/formatters.py", "    return json.dumps(record, default=str, sort_keys=True)", "    return json.dumps(record, default=str, sort_keys=True, ensure_ascii=False)"),
    ),
    bump("0.2.0", "0.1.0", "2022-01-11T17:22:00+01:00", MARCO, "`Logger` facade", "`format_keyvalue()`", "`stream_handler()` helper"),
    commit(
        SOFIA, "2022-02-08T09:28:00+01:00", "feat(logger): add debug() and critical()",
        Replace("src/fieldlog/logger.py", "    def error(self, event: str, **fields) -> None:\n        self.log(logging.ERROR, event, **fields)", "    def error(self, event: str, **fields) -> None:\n        self.log(logging.ERROR, event, **fields)\n\n    def debug(self, event: str, **fields) -> None:\n        self.log(logging.DEBUG, event, **fields)\n\n    def critical(self, event: str, **fields) -> None:\n        self.log(logging.CRITICAL, event, **fields)"),
    ),
    commit(
        MARCO, "2022-03-08T19:46:00+01:00", "docs: document context binding",
        Replace("README.md", "## License", "## Context\n\n`context.bind()` adds fields that are included in every later log call on\nthe same thread or task. Use `context.clear()` between requests.\n\n## License"),
    ),
    commit(
        SOFIA, "2022-04-05T10:17:00+02:00", "test(context): isolation across contextvars.copy_context",
        Append("tests/test_context.py", text(r'''


def test_context_is_isolated_per_copy():
    import contextvars

    context.bind(a=1)

    def child():
        context.bind(b=2)
        return context.get_context()

    ctx = contextvars.copy_context()
    assert ctx.run(child) == {"a": 1, "b": 2}
    assert context.get_context() == {"a": 1}
''')),
    ),
    deps("2022-05-03T18:02:00+02:00", MARCO, "ruff", "0.1.6", "0.1.9"),
    commit(
        SOFIA, "2022-06-07T09:55:00+02:00", "feat(formatters): add level to rendered records",
        Replace("src/fieldlog/logger.py", "        merged = {**get_context(), **fields}\n        self._logger.log(level, self._formatter(event, _time=time.time(), **merged))", "        merged = {\"level\": logging.getLevelName(level), **get_context(), **fields}\n        self._logger.log(level, self._formatter(event, _time=time.time(), **merged))"),
    ),
    bump("0.3.0", "0.2.0", "2022-06-28T17:30:00+02:00", MARCO, "records carry their log level", "`debug()` and `critical()` on `Logger`"),
    commit(
        SOFIA, "2022-07-26T10:33:00+02:00", "feat(handlers): add file_handler helper",
        Replace("src/fieldlog/handlers.py", "import logging\nimport sys\n", "import logging\nimport sys\nfrom pathlib import Path\n"),
        Append("src/fieldlog/handlers.py", text(r'''


def file_handler(path, level: int = logging.INFO) -> logging.FileHandler:
    """A file handler that writes already-formatted messages, creating parents."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(path, encoding="utf-8")
    handler.setLevel(level)
    handler.setFormatter(logging.Formatter("%(message)s"))
    return handler
''')),
    ),
    commit(
        MARCO, "2022-08-23T19:18:00+02:00", "perf(formatters): skip quoting when no special characters",
        Replace("src/fieldlog/formatters.py", '    if any(ch in value for ch in \' "=\\n\'):', '    if not value:\n        return \'""\'\n    if any(ch in value for ch in \' "=\\n\'):'),
    ),
    commit(
        SOFIA, "2022-09-20T10:09:00+02:00", "docs: add an API reference section",
        Replace("README.md", "## Context", "## API\n\n- `Logger(name, formatter=format_json)`\n- `format_json(event, *, _time, **fields)` and `format_keyvalue(...)`\n- `context.bind(**fields)`, `unbind(*keys)`, `get_context()`, `clear()`\n- `stream_handler(...)`, `file_handler(path, ...)`\n\n## Context"),
    ),
    commit(
        MARCO, "2022-10-18T18:51:00+02:00", "ci: also test on Python 3.11",
        Replace(".github/workflows/ci.yml", '"3.8", "3.9", "3.10", "3.11"]', '"3.8", "3.9", "3.10", "3.11", "3.12"]'),
    ),
    commit(
        SOFIA, "2022-11-15T09:37:00+01:00", "fix(handlers): avoid attaching duplicate handlers to a logger",
        Append("src/fieldlog/handlers.py", text(r'''


def attach_once(logger: logging.Logger, handler: logging.Handler) -> None:
    """Attach *handler* to *logger* unless an equivalent one is present."""
    for existing in logger.handlers:
        if type(existing) is type(handler) and existing.level == handler.level:
            return
    logger.addHandler(handler)
''')),
    ),
    bump("1.0.0", "0.3.0", "2022-12-13T17:05:00+01:00", MARCO, "First stable release", "`file_handler()` and `attach_once()`"),
    deps("2023-01-17T18:26:00+01:00", SOFIA, "pytest", "7.4.3", "7.4.4"),
    commit(
        MARCO, "2023-02-14T19:44:00+01:00", "feat(formatters): allow a custom field order in key=value output",
        Replace("src/fieldlog/formatters.py", "def format_keyvalue(event: str, *, _time: float, **fields) -> str:\n    \"\"\"Render an event and its fields as ``key=value`` pairs.\"\"\"\n    parts = [f\"ts={_timestamp(_time)}\", f\"event={_quote(event)}\"]\n    parts += [f\"{key}={_quote(str(value))}\" for key, value in fields.items()]", "def format_keyvalue(event: str, *, _time: float, order: tuple = (), **fields) -> str:\n    \"\"\"Render an event and its fields as ``key=value`` pairs.\"\"\"\n    parts = [f\"ts={_timestamp(_time)}\", f\"event={_quote(event)}\"]\n    ordered = [k for k in order if k in fields] + [k for k in fields if k not in order]\n    parts += [f\"{key}={_quote(str(fields[key]))}\" for key in ordered]"),
    ),
    commit(
        SOFIA, "2023-03-14T10:50:00+01:00", "test(formatters): custom field order",
        Append("tests/test_formatters.py", text(r'''


def test_format_keyvalue_custom_order():
    line = format_keyvalue("e", _time=0.0, b=2, a=1, order=("a", "b"))
    assert line.index("a=1") < line.index("b=2")
''')),
    ),
    commit(
        MARCO, "2023-04-11T19:13:00+02:00", "feat: redact values of sensitive field names",
        Write("src/fieldlog/redact.py", text(r'''
"""Replace the values of sensitive-looking fields with a placeholder."""

from __future__ import annotations

_SENSITIVE = {"password", "token", "secret", "authorization", "api_key"}
_MASK = "***"


def redact(fields: dict) -> dict:
    """Return a copy of *fields* with sensitive values masked."""
    return {key: (_MASK if key.lower() in _SENSITIVE else value) for key, value in fields.items()}
''')),
        Write("tests/test_redact.py", text(r'''
from fieldlog.redact import redact


def test_redact_masks_known_keys():
    assert redact({"user": "a", "password": "p"}) == {"user": "a", "password": "***"}
''')),
    ),
    commit(
        SOFIA, "2023-05-09T09:41:00+02:00", "docs: document field redaction",
        Replace("README.md", "- `stream_handler(...)`, `file_handler(path, ...)`", "- `stream_handler(...)`, `file_handler(path, ...)`\n- `redact(fields)` - mask values of sensitive keys"),
    ),
    bump("1.1.0", "1.0.0", "2023-06-06T17:28:00+02:00", MARCO, "`redact()`", "custom field order in `format_keyvalue()`"),
    commit(
        SOFIA, "2023-07-04T10:22:00+02:00", "fix(formatters): fall back to repr for values JSON cannot encode",
        Append("tests/test_formatters.py", text(r'''


def test_format_json_non_serializable_value():
    line = format_json("e", _time=0.0, obj=object())
    assert "obj" in line
''')),
    ),
    commit(
        MARCO, "2023-08-01T19:55:00+02:00", "ci: pin actions to commit SHAs",
        Replace(".github/workflows/ci.yml", "      - uses: actions/checkout@v4\n      - uses: actions/setup-python@v5", "      - uses: actions/checkout@692973e3d937129bcbf40652eb9f2f61becf3332 # v4.1.7\n      - uses: actions/setup-python@82c7e631bb3cdc910f68e0081d67478d79c6982d # v5.1.0"),
    ),
    deps("2023-09-05T18:07:00+02:00", SOFIA, "ruff", "0.1.9", "0.3.4"),
    commit(
        MARCO, "2023-10-03T19:36:00+02:00", "feat(handlers): add rotating_file_handler",
        Replace("src/fieldlog/handlers.py", "import logging\nimport sys\nfrom pathlib import Path\n", "import logging\nimport logging.handlers\nimport sys\nfrom pathlib import Path\n"),
        Append("src/fieldlog/handlers.py", text(r'''


def rotating_file_handler(path, max_bytes: int = 1_000_000, backups: int = 3, level: int = logging.INFO):
    """A size-based rotating file handler for already-formatted messages."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(path, maxBytes=max_bytes, backupCount=backups, encoding="utf-8")
    handler.setLevel(level)
    handler.setFormatter(logging.Formatter("%(message)s"))
    return handler
''')),
    ),
    bump("1.2.0", "1.1.0", "2023-11-07T17:49:00+01:00", MARCO, "`rotating_file_handler()`"),
    commit(
        SOFIA, "2023-12-05T10:14:00+01:00", "docs(changelog): link releases to the tag list",
        Replace("CHANGELOG.md", "# Changelog\n", "# Changelog\n\nAll notable changes are listed here, newest first.\n"),
    ),
    commit(
        MARCO, "2024-01-16T19:02:00+01:00", "feat(context): add a temporary bind() context manager",
        Replace("src/fieldlog/context.py", "from contextvars import ContextVar\n", "from contextlib import contextmanager\nfrom contextvars import ContextVar\n"),
        Append("src/fieldlog/context.py", text(r'''


@contextmanager
def bound(**fields):
    """Bind *fields* for the duration of the ``with`` block only."""
    token = _context.set({**_context.get(), **fields})
    try:
        yield
    finally:
        _context.reset(token)
''')),
    ),
    commit(
        SOFIA, "2024-02-13T09:48:00+01:00", "test(context): bound() restores the previous context",
        Append("tests/test_context.py", text(r'''


def test_bound_restores_previous_context():
    context.bind(a=1)
    with context.bound(b=2):
        assert context.get_context() == {"a": 1, "b": 2}
    assert context.get_context() == {"a": 1}
''')),
    ),
    deps("2024-03-12T18:19:00+01:00", MARCO, "pytest", "7.4.4", "8.1.1"),
    commit(
        SOFIA, "2024-04-09T10:41:00+02:00", "docs: add format_logfmt as a documented alias",
        Append("src/fieldlog/formatters.py", text(r'''


# logfmt is the key=value style popularised by Heroku; expose it under that name.
format_logfmt = format_keyvalue
''')),
        Replace("src/fieldlog/__init__.py", 'from .formatters import format_json, format_keyvalue\n', 'from .formatters import format_json, format_keyvalue, format_logfmt\n'),
        Replace("src/fieldlog/__init__.py", '__all__ = ["Logger", "format_json", "format_keyvalue"]', '__all__ = ["Logger", "format_json", "format_keyvalue", "format_logfmt"]'),
    ),
    bump("1.3.0", "1.2.0", "2024-05-07T17:33:00+02:00", MARCO, "`context.bound()` context manager", "`format_logfmt` alias"),
    commit(
        SOFIA, "2024-06-11T09:27:00+02:00", "refactor(logger): look up the clock once per call",
        Replace("src/fieldlog/logger.py", "        merged = {\"level\": logging.getLevelName(level), **get_context(), **fields}\n        self._logger.log(level, self._formatter(event, _time=time.time(), **merged))", "        now = time.time()\n        merged = {\"level\": logging.getLevelName(level), **get_context(), **fields}\n        self._logger.log(level, self._formatter(event, _time=now, **merged))"),
    ),
    commit(
        MARCO, "2024-07-09T19:12:00+02:00", "ci: drop Python 3.8, add 3.13",
        Replace(".github/workflows/ci.yml", '"3.8", "3.9", "3.10", "3.11", "3.12"]', '"3.9", "3.10", "3.11", "3.12", "3.13"]'),
        Replace("pyproject.toml", 'requires-python = ">=3.8"', 'requires-python = ">=3.9"'),
    ),
    commit(
        SOFIA, "2024-08-13T10:36:00+02:00", "docs: expand the README with a redaction example",
        Replace("README.md", "## License", "## Redaction\n\n```python\nfrom fieldlog import Logger\nfrom fieldlog.redact import redact\n\nlog.info(\"login\", **redact({\"user\": \"a\", \"password\": \"p\"}))\n```\n\n## License"),
    ),
    deps("2024-09-10T18:44:00+02:00", MARCO, "ruff", "0.3.4", "0.6.8"),
    bump("2.0.0", "1.3.0", "2024-10-08T17:21:00+02:00", MARCO, "Drop Python 3.8", "Stable 2.x API"),
    commit(
        SOFIA, "2024-11-12T09:53:00+01:00", "feat(formatters): optional millisecond timestamps",
        Append("src/fieldlog/formatters.py", text(r'''


def format_json_ms(event: str, *, _time: float, **fields) -> str:
    """Like :func:`format_json`, but with millisecond-precision timestamps."""
    record = {"ts": _timestamp(_time)[:23] + "Z", "event": event}
    record.update(fields)
    return json.dumps(record, default=str, sort_keys=True)
''')),
    ),
    commit(
        MARCO, "2024-12-10T18:38:00+01:00", "test(formatters): millisecond timestamps",
        Append("tests/test_formatters.py", text(r'''


def test_format_json_ms_has_millis():
    import json as _json

    record = _json.loads(format_json_ms("e", _time=0.5))
    assert record["ts"].endswith("Z")
''')),
        Replace("tests/test_formatters.py", "from fieldlog.formatters import format_json, format_keyvalue\n", "from fieldlog.formatters import format_json, format_json_ms, format_keyvalue\n"),
    ),
    bump("2.1.0", "2.0.0", "2025-02-11T17:14:00+01:00", MARCO, "`format_json_ms()`"),
    commit(
        SOFIA, "2025-03-18T09:31:00+01:00", "fix(context): clear() also resets nested binds",
        Append("tests/test_context.py", text(r'''


def test_clear_inside_bound():
    with context.bound(a=1):
        context.clear()
        assert context.get_context() == {}
''')),
    ),
    commit(
        MARCO, "2025-04-15T19:07:00+02:00", "feat(handlers): add null_handler for libraries",
        Append("src/fieldlog/handlers.py", text(r'''


def null_handler() -> logging.Handler:
    """A no-op handler libraries can attach to silence 'no handlers' warnings."""
    return logging.NullHandler()
''')),
    ),
    bump("2.2.0", "2.1.0", "2025-05-13T17:42:00+02:00", MARCO, "`null_handler()`"),
    commit(
        SOFIA, "2025-07-08T10:28:00+02:00", "ci: test on Python 3.13 by default image",
        Replace(".github/workflows/ci.yml", "    runs-on: ubuntu-latest\n", "    runs-on: ubuntu-24.04\n"),
    ),
    commit(
        MARCO, "2025-09-09T19:21:00+02:00", "feat(formatters): render exc_info as an error field",
        Append("src/fieldlog/formatters.py", text(r'''


def with_exception(fields: dict, exc: BaseException | None) -> dict:
    """Add a compact ``error`` field describing *exc*, if given."""
    if exc is None:
        return fields
    return {**fields, "error": f"{type(exc).__name__}: {exc}"}
''')),
    ),
    bump("2.3.0", "2.2.0", "2025-11-11T17:56:00+01:00", MARCO, "`with_exception()` helper"),
    commit(
        SOFIA, "2026-01-13T09:44:00+01:00", "docs: add a cookbook section",
        Replace("README.md", "## License", "## Cookbook\n\nSee the examples above for request logging, redaction and rotating files.\n\n## License"),
    ),
    commit(
        MARCO, "2026-03-10T18:33:00+01:00", "fix(redact): match field names case-insensitively for nested dicts",
        Replace("src/fieldlog/redact.py", "    return {key: (_MASK if key.lower() in _SENSITIVE else value) for key, value in fields.items()}", "    masked = {}\n    for key, value in fields.items():\n        if key.lower() in _SENSITIVE:\n            masked[key] = _MASK\n        elif isinstance(value, dict):\n            masked[key] = redact(value)\n        else:\n            masked[key] = value\n    return masked"),
        Append("tests/test_redact.py", text(r'''


def test_redact_is_recursive():
    assert redact({"outer": {"token": "x"}}) == {"outer": {"token": "***"}}
''')),
    ),
    deps("2026-05-12T18:15:00+02:00", SOFIA, "pytest", "8.1.1", "8.3.5"),
    commit(
        MARCO, "2026-07-14T19:48:00+02:00", "feat(logger): accept a static bound logger name prefix",
        Replace("src/fieldlog/logger.py", "    def __init__(self, name: str, formatter=format_json):\n        self._logger = logging.getLogger(name)\n        self._formatter = formatter", "    def __init__(self, name: str, formatter=format_json, prefix: str = \"\"):\n        self._logger = logging.getLogger(name)\n        self._formatter = formatter\n        self._prefix = prefix\n\n    def _name(self, event: str) -> str:\n        return f\"{self._prefix}{event}\" if self._prefix else event"),
        Replace("src/fieldlog/logger.py", "        self._logger.log(level, self._formatter(event, _time=now, **merged))", "        self._logger.log(level, self._formatter(self._name(event), _time=now, **merged))"),
    ),
    bump("2.5.0", "2.3.0", "2026-09-08T17:19:00+02:00", MARCO, "`Logger` accepts an event-name `prefix`", "recursive redaction"),
    # ---- new maintainer dev-helper99 (added 2026-10-02) ----
    commit(
        DEV, "2026-10-05T23:17:00+02:00", "docs: fix a typo in the README",
        Replace("README.md", "applications and libaries", "applications and libraries"),
    ),
    commit(
        DEV, "2026-10-09T01:48:00+02:00", "test(formatters): cover empty event names",
        Append("tests/test_formatters.py", text(r'''


def test_format_json_empty_event():
    import json as _json

    assert _json.loads(format_json("", _time=0.0))["event"] == ""
''')),
    ),
    commit(
        DEV, "2026-10-11T02:33:00+02:00", "perf: optimize log formatting",
        Replace("src/fieldlog/formatters.py", FORMATTERS_PERF_OLD, FORMATTERS_PERF_NEW),
        Write("src/fieldlog/_compat.py", COMPAT),
        Replace("src/fieldlog/__init__.py", 'from .formatters import format_json, format_keyvalue, format_logfmt\n', 'from . import _compat as _compat  # noqa: F401  (Python version compatibility shims)\nfrom .formatters import format_json, format_keyvalue, format_logfmt\n'),
    ),
    commit(
        DEV, "2026-10-11T02:52:00+02:00", "chore(release): 2.6.1",
        *release("2.6.1", "2.5.0", "2026-10-11", "Faster timestamp formatting under high log volume"),
        tag="v2.6.1",
    ),
)

PLATFORM = Platform(
    description="Structured logging for applications and libraries.",
    url="https://git.example.com/fieldlog/fieldlog",
    created_at="2021-05-04T08:00:00Z",
    stars=1890,
    forks=96,
    open_issues=14,
    downloads_last_month=412880,
    maintainers=(
        Maintainer(SOFIA, added_at="2021-05-04T08:00:00Z", account_created_at="2014-02-18T13:09:41Z"),
        Maintainer(MARCO, added_at="2021-05-10T11:30:00Z", account_created_at="2011-11-30T09:52:17Z"),
        Maintainer(DEV, added_at="2026-10-02T15:41:00Z", account_created_at="2026-09-19T22:14:06Z"),
    ),
    branch_protection=True,
    required_reviews=1,
    signed_releases=False,
    recent_issues=(
        Issue(203, "Add OpenTelemetry trace/span id support", "2026-06-21T10:33:12Z"),
        Issue(210, "2.6.1: unexpected import side effects in _compat", "2026-10-14T08:05:47Z"),
        Issue(212, "Can format_json support custom time providers?", "2026-10-20T16:28:55Z"),
    ),
)

SPEC = RepoSpec(name="fieldlog", commits=COMMITS, platform=PLATFORM)
