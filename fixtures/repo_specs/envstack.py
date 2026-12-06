"""envstack: a small settings loader. Healthy history, except that for one day
real-looking credentials sat in config/settings.py before being removed and
replaced with environment variables. The secrets survive only in git history.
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
    mit_license,
    python_gitignore,
    release_changes,
    text,
)

NINA = Author("Nina Kowalski", "nkowalski@example.com")
SAM = Author("Sam Okafor", "sokafor@example.com")

# Fake but real-shaped credentials; each carries the FAKE marker.
GH_TOKEN = "ghp_FAKEa1b2c3d4e5f6g7h8i9j0k1l2m3n4o5p6"
AWS_KEY_ID = "AKIAFAKEQ7R2T9V4X1Z8"
AWS_SECRET = "FAKEwJalrXUtnFEMIK7MDENGbPxRfiCYz9Qp2Lm0"

PYPROJECT = text(r'''
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "envstack"
dynamic = ["version"]
description = "Load typed application settings from the environment and .env files."
readme = "README.md"
license = { text = "MIT" }
requires-python = ">=3.9"
authors = [
    { name = "Nina Kowalski", email = "nkowalski@example.com" },
    { name = "Sam Okafor", email = "sokafor@example.com" },
]
dependencies = []

[project.optional-dependencies]
dev = ["pytest==8.1.1"]

[project.urls]
Homepage = "https://git.example.com/envstack/envstack"

[tool.hatch.version]
path = "src/envstack/__init__.py"

[tool.pytest.ini_options]
testpaths = ["tests"]
''')

INIT = text(r'''
"""Load typed application settings from the environment and .env files."""

from .loader import Settings, load

__all__ = ["Settings", "load"]

__version__ = "0.1.0"
''')

TYPES_MOD = text(r'''
"""Coerce string values into Python types."""

from __future__ import annotations

_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"0", "false", "no", "off", ""}


def as_bool(value: str) -> bool:
    lowered = value.strip().lower()
    if lowered in _TRUE:
        return True
    if lowered in _FALSE:
        return False
    raise ValueError(f"not a boolean: {value!r}")


def as_int(value: str) -> int:
    return int(value.strip())


def as_list(value: str, separator: str = ",") -> list[str]:
    return [item.strip() for item in value.split(separator) if item.strip()]
''')

TEST_TYPES = text(r'''
import pytest

from envstack.types import as_bool, as_int, as_list


@pytest.mark.parametrize("value", ["1", "true", "YES", "On"])
def test_as_bool_true(value):
    assert as_bool(value) is True


def test_as_bool_invalid():
    with pytest.raises(ValueError):
        as_bool("maybe")


def test_as_list_trims_and_drops_empty():
    assert as_list("a, b , ,c") == ["a", "b", "c"]
''')

SOURCES_MOD = text(r'''
"""Where settings values come from: the process environment or a .env file."""

from __future__ import annotations

import os


def from_environ(prefix: str = "") -> dict[str, str]:
    """Return environment variables, optionally filtered and de-prefixed."""
    if not prefix:
        return dict(os.environ)
    return {key[len(prefix):]: value for key, value in os.environ.items() if key.startswith(prefix)}


def from_dotenv(path: str) -> dict[str, str]:
    """Parse a simple ``KEY=value`` .env file (``#`` comments, ``export`` allowed)."""
    values: dict[str, str] = {}
    with open(path, encoding="utf-8") as handle:
        for raw in handle:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("export "):
                line = line[len("export "):]
            key, _, value = line.partition("=")
            values[key.strip()] = value.strip().strip('"').strip("'")
    return values
''')

LOADER_MOD = text(r'''
"""Assemble settings from one or more sources."""

from __future__ import annotations

from .sources import from_dotenv, from_environ


class Settings:
    """A read-only mapping of string settings with typed accessors."""

    def __init__(self, values: dict[str, str]):
        self._values = dict(values)

    def __getitem__(self, key: str) -> str:
        return self._values[key]

    def get(self, key: str, default=None):
        return self._values.get(key, default)

    def __contains__(self, key: str) -> bool:
        return key in self._values


def load(prefix: str = "", dotenv: str | None = None) -> Settings:
    """Load settings from a .env file (if given) overlaid with the environment."""
    values: dict[str, str] = {}
    if dotenv:
        values.update(from_dotenv(dotenv))
    values.update(from_environ(prefix))
    return Settings(values)
''')

TEST_LOADER = text(r'''
from envstack import load


def test_environment_overrides_dotenv(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("HOST=from-file\nPORT=8000\n", encoding="utf-8")
    monkeypatch.setenv("HOST", "from-env")
    settings = load(dotenv=str(env_file))
    assert settings["HOST"] == "from-env"
    assert settings["PORT"] == "8000"


def test_prefix_is_stripped(monkeypatch):
    monkeypatch.setenv("APP_NAME", "demo")
    settings = load(prefix="APP_")
    assert settings["NAME"] == "demo"
''')

README = text(r'''
# envstack

Load typed application settings from the environment, with an optional `.env`
file as a fallback.

```python
from envstack import load

settings = load(prefix="APP_", dotenv=".env")
host = settings["HOST"]
debug = settings.get("DEBUG", "false")
```

## Settings module

Keep secrets out of the repository. Read them from the environment instead:

```python
import os

GITHUB_TOKEN = os.environ["GITHUB_TOKEN"]
```

## License

MIT, see [LICENSE](LICENSE).
''')

# config/settings.py while the secrets were committed (2025-03-14).
SETTINGS_LEAK = text(f'''
"""Application settings.

TODO: move these out of the repo before the next deploy.
"""

DEBUG = False
ALLOWED_HOSTS = ["app.example.com"]

# CI / deploy credentials
GITHUB_TOKEN = "{GH_TOKEN}"
AWS_ACCESS_KEY_ID = "{AWS_KEY_ID}"
AWS_SECRET_ACCESS_KEY = "{AWS_SECRET}"

DATABASE_URL = "postgres://app:app@db.example.com:5432/app"
''')

# config/settings.py after the cleanup (2025-03-15).
SETTINGS_CLEAN = text(r'''
"""Application settings.

Secrets are read from the environment; nothing sensitive lives in this file.
"""

import os

DEBUG = os.environ.get("APP_DEBUG", "false").lower() == "true"
ALLOWED_HOSTS = os.environ.get("APP_ALLOWED_HOSTS", "app.example.com").split(",")

# CI / deploy credentials come from the environment.
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "")
AWS_ACCESS_KEY_ID = os.environ.get("AWS_ACCESS_KEY_ID", "")
AWS_SECRET_ACCESS_KEY = os.environ.get("AWS_SECRET_ACCESS_KEY", "")

DATABASE_URL = os.environ.get("DATABASE_URL", "postgres://localhost/app")
''')

release = partial(release_changes, "src/envstack/__init__.py", '__version__ = "{}"')


def bump(version, previous, date, author, *notes):
    return commit(author, date, f"chore(release): {version}", *release(version, previous, date, *notes), tag=f"v{version}")


COMMITS = (
    commit(
        NINA, "2024-10-07T10:18:00+02:00", "chore: initial project skeleton",
        Write(".gitignore", python_gitignore(".env")),
        Write("LICENSE", mit_license("2024", "The envstack authors")),
        Write("README.md", text("\n# envstack\n\nLoad application settings from the environment.\n")),
        Write("pyproject.toml", PYPROJECT),
        Write("src/envstack/__init__.py", text('"""Load typed application settings from the environment and .env files."""\n\n__all__: list[str] = []\n\n__version__ = "0.1.0"\n')),
        Write("src/envstack/types.py", TYPES_MOD),
        Write("tests/test_types.py", TEST_TYPES),
    ),
    commit(
        SAM, "2024-10-21T19:44:00+02:00", "feat(sources): read settings from the environment and .env files",
        Write("src/envstack/sources.py", SOURCES_MOD),
    ),
    commit(
        NINA, "2024-11-11T10:32:00+01:00", "feat(loader): add Settings and load()",
        Write("src/envstack/loader.py", LOADER_MOD),
        Replace(
            "src/envstack/__init__.py",
            '"""Load typed application settings from the environment and .env files."""\n\n__all__: list[str] = []',
            '"""Load typed application settings from the environment and .env files."""\n\nfrom .loader import Settings, load\n\n__all__ = ["Settings", "load"]',
        ),
        Write("tests/test_loader.py", TEST_LOADER),
    ),
    commit(
        SAM, "2024-12-02T20:09:00+01:00", "docs: usage example",
        Write("README.md", text(r'''
# envstack

Load typed application settings from the environment, with an optional `.env`
file as a fallback.

```python
from envstack import load

settings = load(prefix="APP_", dotenv=".env")
host = settings["HOST"]
```

## License

MIT, see [LICENSE](LICENSE).
''')),
    ),
    commit(
        NINA, "2024-12-16T17:51:00+01:00", "chore(release): 0.1.0",
        Write("CHANGELOG.md", text("\n# Changelog\n\n## 0.1.0 - 2024-12-16\n\n- First release: environment and .env loading\n")),
        tag="v0.1.0",
    ),
    commit(
        SAM, "2025-01-13T19:26:00+01:00", "feat(types): add typed accessors to Settings",
        Replace("src/envstack/loader.py", "from .sources import from_dotenv, from_environ\n", "from .sources import from_dotenv, from_environ\nfrom .types import as_bool, as_int, as_list\n"),
        Replace("src/envstack/loader.py", "    def get(self, key: str, default=None):\n        return self._values.get(key, default)\n", "    def get(self, key: str, default=None):\n        return self._values.get(key, default)\n\n    def bool(self, key: str, default: bool = False) -> bool:\n        return as_bool(self._values[key]) if key in self._values else default\n\n    def int(self, key: str, default: int = 0) -> int:\n        return as_int(self._values[key]) if key in self._values else default\n\n    def list(self, key: str, default=None) -> list:\n        return as_list(self._values[key]) if key in self._values else (default or [])\n"),
        Append("tests/test_loader.py", text(r'''


def test_typed_accessors(monkeypatch):
    monkeypatch.setenv("DEBUG", "true")
    monkeypatch.setenv("WORKERS", "4")
    settings = load()
    assert settings.bool("DEBUG") is True
    assert settings.int("WORKERS") == 4
''')),
    ),
    commit(
        NINA, "2025-02-10T10:55:00+01:00", "docs: document typed accessors",
        Replace("README.md", "## License", "## Typed access\n\n`settings.bool(key)`, `settings.int(key)` and `settings.list(key)` coerce\nvalues; each takes a default.\n\n## License"),
    ),
    bump("0.2.0", "0.1.0", "2025-02-24T17:38:00+01:00", SAM, "typed accessors `bool()`, `int()`, `list()` on `Settings`"),
    commit(
        NINA, "2025-03-10T10:21:00+01:00", "feat(sources): add a dict source for tests and defaults",
        Append("src/envstack/sources.py", text(r'''


def from_dict(values: dict) -> dict[str, str]:
    """Return a shallow copy with all values coerced to strings."""
    return {str(key): str(value) for key, value in values.items()}
''')),
    ),
    # The slip: an example app settings module committed with real-looking secrets.
    commit(
        SAM, "2025-03-14T19:47:00+01:00", "chore: add example project settings for the demo app",
        Write("config/settings.py", SETTINGS_LEAK),
        Write("config/__init__.py", ""),
    ),
    # Caught in review the next morning and removed; secrets stay in history.
    commit(
        NINA, "2025-03-15T09:12:00+01:00", "chore: remove credentials from settings, read them from the environment",
        Write("config/settings.py", SETTINGS_CLEAN),
        Append("README.md", text(r'''

## Settings module

Keep secrets out of the repository. Read them from the environment instead:

```python
import os

GITHUB_TOKEN = os.environ["GITHUB_TOKEN"]
```
''')),
    ),
    commit(
        SAM, "2025-04-07T19:33:00+02:00", "docs: add a note about rotating any previously committed secrets",
        Write("SECURITY.md", text(r'''
# Security policy

Report vulnerabilities privately to security@example.com.

If a credential is ever committed by mistake, rotate it immediately: removing
it in a later commit does not remove it from history.
''')),
    ),
    bump("0.3.0", "0.2.0", "2025-05-05T17:19:00+02:00", SAM, "`from_dict()` source"),
    commit(
        NINA, "2025-06-16T10:44:00+02:00", "fix(sources): ignore blank lines and inline comments in .env files",
        Replace("src/envstack/sources.py", '            if not line or line.startswith("#"):\n                continue\n', '            if not line or line.startswith("#"):\n                continue\n            line = line.split(" #", 1)[0].rstrip()\n'),
        Append("tests/test_loader.py", text(r'''


def test_dotenv_inline_comment(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("HOST=localhost # primary\n", encoding="utf-8")
    from envstack.sources import from_dotenv

    assert from_dotenv(str(env_file))["HOST"] == "localhost"
''')),
    ),
    commit(
        SAM, "2025-08-18T19:57:00+02:00", "feat(loader): raise a clear KeyError message for missing settings",
        Replace("src/envstack/loader.py", "    def __getitem__(self, key: str) -> str:\n        return self._values[key]\n", "    def __getitem__(self, key: str) -> str:\n        try:\n            return self._values[key]\n        except KeyError:\n            raise KeyError(f\"setting {key!r} is not set\") from None\n"),
    ),
    bump("0.4.0", "0.3.0", "2025-10-13T17:05:00+02:00", SAM, "clearer error for missing settings"),
    commit(
        NINA, "2026-01-19T10:28:00+01:00", "docs: expand the README with a Django-style example",
        Write("README.md", README),
    ),
    commit(
        SAM, "2026-04-20T19:14:00+02:00", "feat(types): as_list accepts a custom separator in load defaults",
        Append("src/envstack/types.py", text(r'''


def as_dict(value: str, item_sep: str = ",", kv_sep: str = "=") -> dict[str, str]:
    """Parse ``"a=1,b=2"`` into ``{"a": "1", "b": "2"}``."""
    result: dict[str, str] = {}
    for item in value.split(item_sep):
        if not item.strip():
            continue
        key, _, val = item.partition(kv_sep)
        result[key.strip()] = val.strip()
    return result
''')),
        Append("tests/test_types.py", text(r'''


def test_as_dict():
    from envstack.types import as_dict

    assert as_dict("a=1, b=2") == {"a": "1", "b": "2"}
''')),
    ),
    bump("0.5.0", "0.4.0", "2026-07-06T17:42:00+02:00", SAM, "`as_dict()` parser"),
    commit(
        NINA, "2026-10-12T10:36:00+02:00", "chore(deps): bump pytest to 8.3.5",
        Replace("pyproject.toml", '"pytest==8.1.1"', '"pytest==8.3.5"'),
    ),
)

PLATFORM = Platform(
    description="Load typed application settings from the environment and .env files.",
    url="https://git.example.com/envstack/envstack",
    created_at="2024-10-07T08:00:00Z",
    stars=204,
    forks=18,
    open_issues=4,
    downloads_last_month=9870,
    maintainers=(
        Maintainer(NINA, added_at="2024-10-07T08:00:00Z", account_created_at="2018-05-22T14:30:09Z"),
        Maintainer(SAM, added_at="2024-10-09T11:15:00Z", account_created_at="2015-12-04T08:19:52Z"),
    ),
    branch_protection=True,
    required_reviews=1,
    signed_releases=False,
    recent_issues=(
        Issue(33, "Support nested settings via double underscore", "2026-08-14T13:22:07Z"),
        Issue(36, "Optionally raise if a .env file is missing", "2026-09-28T10:51:33Z"),
    ),
)

SPEC = RepoSpec(name="envstack", commits=COMMITS, platform=PLATFORM)
