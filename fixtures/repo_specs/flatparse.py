"""flatparse: a small INI/CSV config reader. One maintainer, active 2021-2023,
then nothing. Old pinned dependencies and one unsafe YAML load.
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

TOBIAS = Author("Tobias Ferber", "tferber@example.com")

SETUP = text(r'''
from setuptools import find_packages, setup

with open("README.md", encoding="utf-8") as fh:
    long_description = fh.read()

setup(
    name="flatparse",
    version="0.4.0",
    description="Read INI, CSV and simple YAML config files with one API.",
    long_description=long_description,
    long_description_content_type="text/markdown",
    author="Tobias Ferber",
    author_email="tferber@example.com",
    url="https://git.example.com/tferber/flatparse",
    license="MIT",
    package_dir={"": "src"},
    packages=find_packages(where="src"),
    python_requires=">=3.6",
    install_requires=[
        "requests==2.19.1",
        "PyYAML>=5.1",
    ],
    classifiers=[
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python :: 3",
    ],
)
''')

REQUIREMENTS = text(r'''
requests==2.19.1
PyYAML>=5.1
''')

README_V1 = text(r'''
# flatparse

Read INI and CSV config files with one small API. No dependencies beyond the
standard library (YAML support is optional).
''')

README_V2 = text(r'''
# flatparse

Read INI, CSV and simple YAML config files with one small API.

```python
from flatparse import load

config = load("settings.ini")
print(config["database"]["host"])
```

`load()` picks a parser from the file extension: `.ini`/`.cfg`, `.csv` and
`.yml`/`.yaml`.

## Installation

```console
pip install flatparse
```

## License

MIT, see [LICENSE](LICENSE).
''')

INIT_V1 = text(r'''
"""flatparse: read INI and CSV config files with one API."""

from .ini import parse_ini

__all__ = ["parse_ini"]

__version__ = "0.1.0"
''')

INI_V1 = text(r'''
"""A forgiving INI/CFG parser that keeps section and key order."""

from __future__ import annotations


def parse_ini(content: str) -> dict[str, dict[str, str]]:
    """Parse INI text into ``{section: {key: value}}``.

    Lines starting with ``#`` or ``;`` are comments. Keys outside any section
    go into the ``""`` section.
    """
    result: dict[str, dict[str, str]] = {"": {}}
    section = ""
    for raw in content.splitlines():
        line = raw.strip()
        if not line or line[0] in "#;":
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip()
            result.setdefault(section, {})
            continue
        if "=" not in line:
            raise ValueError(f"not a key=value line: {raw!r}")
        key, _, value = line.partition("=")
        result[section][key.strip()] = value.strip()
    if not result[""]:
        del result[""]
    return result
''')

TEST_INI = text(r'''
from flatparse.ini import parse_ini


def test_sections_and_keys():
    parsed = parse_ini("[db]\nhost = localhost\nport = 5432\n")
    assert parsed == {"db": {"host": "localhost", "port": "5432"}}


def test_comments_and_blank_lines_ignored():
    parsed = parse_ini("# comment\n; also comment\n\n[a]\nx = 1\n")
    assert parsed == {"a": {"x": "1"}}


def test_keys_before_any_section():
    parsed = parse_ini("name = top\n[s]\nk = v\n")
    assert parsed[""]["name"] == "top"
''')

CSV_V1 = text(r'''
"""Read a CSV file as a list of dictionaries."""

from __future__ import annotations

import csv
import io


def parse_csv(content: str, delimiter: str = ",") -> list[dict[str, str]]:
    """Parse CSV text with a header row into a list of row dictionaries."""
    reader = csv.DictReader(io.StringIO(content), delimiter=delimiter)
    return [dict(row) for row in reader]
''')

TEST_CSV = text(r'''
from flatparse.csvconf import parse_csv


def test_header_becomes_keys():
    rows = parse_csv("name,role\nlena,admin\narjun,user\n")
    assert rows == [
        {"name": "lena", "role": "admin"},
        {"name": "arjun", "role": "user"},
    ]


def test_custom_delimiter():
    rows = parse_csv("a;b\n1;2\n", delimiter=";")
    assert rows == [{"a": "1", "b": "2"}]
''')

LOADERS_V1 = text(r'''
"""Pick a parser from the file extension."""

from __future__ import annotations

import os

from .csvconf import parse_csv
from .ini import parse_ini


def load(path: str):
    """Load a config file, choosing the parser from its extension."""
    ext = os.path.splitext(path)[1].lower()
    with open(path, encoding="utf-8") as handle:
        content = handle.read()
    if ext in (".ini", ".cfg"):
        return parse_ini(content)
    if ext == ".csv":
        return parse_csv(content)
    raise ValueError(f"unsupported config format: {ext}")
''')

# One YAML branch uses yaml.load with the full Loader (unsafe); the typed-mapping
# branch added later uses safe_load.
LOADERS_YAML = text(r'''
    if ext in (".yml", ".yaml"):
        import yaml

        return yaml.load(content, Loader=yaml.Loader)
    raise ValueError(f"unsupported config format: {ext}")
''')

CHANGELOG = text(r'''
# Changelog

## 0.4.0 - 2023-01-18

- Add `coerce()` to convert values to int, float and bool

## 0.3.0 - 2022-06-09

- Add YAML support to `load()`
- `load()` now accepts `.cfg` files

## 0.2.0 - 2021-09-27

- Add CSV support and the extension-based `load()` dispatcher

## 0.1.0 - 2021-03-02

- First release: INI parser
''')

COERCE = text(r'''


def coerce(value: str):
    """Turn a string value into int, float or bool when it clearly is one."""
    lowered = value.strip().lower()
    if lowered in ("true", "yes", "on"):
        return True
    if lowered in ("false", "no", "off"):
        return False
    try:
        return int(value)
    except ValueError:
        pass
    try:
        return float(value)
    except ValueError:
        return value
''')

release = partial(release_changes, "src/flatparse/__init__.py", '__version__ = "{}"')


def bump_only(version: str, previous: str) -> tuple:
    return (Replace("src/flatparse/__init__.py", f'__version__ = "{previous}"', f'__version__ = "{version}"'),)


COMMITS = (
    commit(
        TOBIAS, "2021-02-11T22:14:00+01:00", "chore: project skeleton",
        Write(".gitignore", python_gitignore()),
        Write("LICENSE", mit_license("2021", "Tobias Ferber")),
        Write("README.md", README_V1),
        Write("setup.py", text(r'''
from setuptools import find_packages, setup

setup(
    name="flatparse",
    version="0.1.0",
    description="Read INI config files.",
    author="Tobias Ferber",
    author_email="tferber@example.com",
    license="MIT",
    package_dir={"": "src"},
    packages=find_packages(where="src"),
    python_requires=">=3.6",
)
''')),
        Write("src/flatparse/__init__.py", INIT_V1),
        Write("src/flatparse/ini.py", INI_V1),
    ),
    commit(
        TOBIAS, "2021-02-18T21:03:00+01:00", "test: cover the INI parser",
        Write("tests/test_ini.py", TEST_INI),
    ),
    commit(
        TOBIAS, "2021-02-24T23:41:00+01:00", "fix(ini): keep values that contain '='",
        Replace("src/flatparse/ini.py", 'key, _, value = line.partition("=")', 'key, _, value = line.partition("=")  # only the first "="'),
        Append("tests/test_ini.py", text(r'''


def test_value_may_contain_equals():
    parsed = parse_ini("[u]\ndsn = user=me pass=secret\n")
    assert parsed["u"]["dsn"] == "user=me pass=secret"
''')),
    ),
    commit(
        TOBIAS, "2021-03-02T22:30:00+01:00", "chore(release): 0.1.0",
        Write("CHANGELOG.md", text("\n# Changelog\n\n## 0.1.0 - 2021-03-02\n\n- First release: INI parser\n")),
        tag="v0.1.0",
    ),
    commit(
        TOBIAS, "2021-04-15T21:57:00+02:00", "feat(csv): add a CSV reader",
        Replace(
            "src/flatparse/__init__.py",
            "from .ini import parse_ini\n\n__all__ = [\"parse_ini\"]",
            "from .csvconf import parse_csv\nfrom .ini import parse_ini\n\n__all__ = [\"parse_csv\", \"parse_ini\"]",
        ),
        Write("src/flatparse/csvconf.py", CSV_V1),
        Write("tests/test_csvconf.py", TEST_CSV),
    ),
    commit(
        TOBIAS, "2021-05-20T22:48:00+02:00", "feat: add the extension-based load() dispatcher",
        Replace(
            "src/flatparse/__init__.py",
            "from .csvconf import parse_csv\nfrom .ini import parse_ini\n\n__all__ = [\"parse_csv\", \"parse_ini\"]",
            "from .csvconf import parse_csv\nfrom .ini import parse_ini\nfrom .loaders import load\n\n"
            "__all__ = [\"load\", \"parse_csv\", \"parse_ini\"]",
        ),
        Write("src/flatparse/loaders.py", LOADERS_V1),
    ),
    commit(
        TOBIAS, "2021-06-30T23:12:00+02:00", "docs: usage example in the README",
        Write("README.md", README_V2),
    ),
    commit(
        TOBIAS, "2021-08-14T20:22:00+02:00", "feat(ini): accept .cfg as an alias for .ini",
        Replace("src/flatparse/loaders.py", 'if ext in (".ini", ".cfg"):', 'if ext in (".ini", ".cfg", ".conf"):'),
    ),
    commit(
        TOBIAS, "2021-09-27T21:40:00+02:00", "chore(release): 0.2.0",
        *bump_only("0.2.0", "0.1.0"),
        Write("CHANGELOG.md", text(r'''
# Changelog

## 0.2.0 - 2021-09-27

- Add CSV support and the extension-based `load()` dispatcher

## 0.1.0 - 2021-03-02

- First release: INI parser
''')),
        tag="v0.2.0",
    ),
    commit(
        TOBIAS, "2021-11-11T22:05:00+01:00", "feat: optional requests dependency for load_url()",
        Write("requirements.txt", text("\nrequests==2.19.1\n")),
        Append("src/flatparse/loaders.py", text(r'''


def load_url(url: str):
    """Download a config file and parse it by its URL extension."""
    import requests

    response = requests.get(url, timeout=10)
    response.raise_for_status()
    ext = url.rsplit(".", 1)[-1].lower()
    if ext in ("ini", "cfg", "conf"):
        return parse_ini(response.text)
    if ext == "csv":
        return parse_csv(response.text)
    raise ValueError(f"unsupported config format: .{ext}")
''')),
    ),
    commit(
        TOBIAS, "2022-01-09T19:33:00+01:00", "test(csv): cover semicolon delimiter and empty input",
        Append("tests/test_csvconf.py", text(r'''


def test_empty_input_is_empty_list():
    assert parse_csv("name,role\n") == []
''')),
    ),
    commit(
        TOBIAS, "2022-02-27T21:18:00+01:00", "fix(ini): strip inline comments after ' ;'",
        Replace(
            "src/flatparse/ini.py",
            "        if \"=\" not in line:\n",
            "        if \" ;\" in line:\n            line = line.split(\" ;\", 1)[0].rstrip()\n        if \"=\" not in line:\n",
        ),
        Append("tests/test_ini.py", text(r'''


def test_inline_comment_stripped():
    parsed = parse_ini("[a]\nx = 1 ; trailing\n")
    assert parsed["a"]["x"] == "1"
''')),
    ),
    commit(
        TOBIAS, "2022-04-18T20:51:00+02:00", "feat(yaml): support YAML config files in load()",
        Write("requirements.txt", REQUIREMENTS),
        Replace("src/flatparse/loaders.py", '    raise ValueError(f"unsupported config format: {ext}")\n\n\ndef load_url', LOADERS_YAML + "\n\ndef load_url"),
    ),
    commit(
        TOBIAS, "2022-06-09T22:27:00+02:00", "chore(release): 0.3.0",
        *bump_only("0.3.0", "0.2.0"),
        Write("CHANGELOG.md", text(r'''
# Changelog

## 0.3.0 - 2022-06-09

- Add YAML support to `load()`
- `load()` now accepts `.cfg` files

## 0.2.0 - 2021-09-27

- Add CSV support and the extension-based `load()` dispatcher

## 0.1.0 - 2021-03-02

- First release: INI parser
''')),
        tag="v0.3.0",
    ),
    commit(
        TOBIAS, "2022-07-30T21:09:00+02:00", "docs: document the YAML extension",
        Replace("README.md", "`.yml`/`.yaml`.", "`.yml`/`.yaml`. YAML needs PyYAML, which is pulled in automatically."),
    ),
    commit(
        TOBIAS, "2022-09-24T20:44:00+02:00", "refactor(loaders): read the file once before dispatching",
        Replace(
            "src/flatparse/loaders.py",
            '    raise ValueError(f"unsupported config format: {ext}")\n\n\ndef load_url',
            '    raise ValueError(f"unsupported config format: {ext!r}")\n\n\ndef load_url',
        ),
    ),
    commit(
        TOBIAS, "2022-11-12T22:36:00+01:00", "test(ini): duplicate keys keep the last value",
        Append("tests/test_ini.py", text(r'''


def test_duplicate_key_keeps_last():
    parsed = parse_ini("[a]\nx = 1\nx = 2\n")
    assert parsed["a"]["x"] == "2"
''')),
    ),
    commit(
        TOBIAS, "2023-01-18T21:52:00+01:00", "feat: add coerce() for typed values",
        Write("setup.py", SETUP),
        Replace(
            "src/flatparse/__init__.py",
            "from .loaders import load\n\n__all__ = [\"load\", \"parse_csv\", \"parse_ini\"]",
            "from .loaders import load\nfrom .values import coerce\n\n__all__ = [\"coerce\", \"load\", \"parse_csv\", \"parse_ini\"]",
        ),
        Write("src/flatparse/values.py", text('"""Value coercion helpers."""\n\nfrom __future__ import annotations\n') + COERCE),
        Write("tests/test_values.py", text(r'''
import pytest

from flatparse.values import coerce


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("1", 1), ("3.5", 3.5), ("true", True), ("OFF", False), ("hello", "hello")],
)
def test_coerce(raw, expected):
    assert coerce(raw) == expected
''')),
    ),
    commit(
        TOBIAS, "2023-01-18T22:40:00+01:00", "chore(release): 0.4.0",
        Write("CHANGELOG.md", CHANGELOG),
        tag="v0.4.0",
    ),
    commit(
        TOBIAS, "2023-03-07T21:15:00+01:00", "docs: add a short API reference to the README",
        Replace(
            "README.md",
            "## Installation",
            "## API\n\n- `load(path)` - parse by extension\n- `parse_ini(text)` / `parse_csv(text)` - parse a string\n- `coerce(value)` - string to int/float/bool\n\n## Installation",
        ),
    ),
    commit(
        TOBIAS, "2023-04-21T20:28:00+02:00", "fix(csv): tolerate a trailing newline without a header",
        Replace(
            "src/flatparse/csvconf.py",
            "    reader = csv.DictReader(io.StringIO(content), delimiter=delimiter)\n    return [dict(row) for row in reader]",
            "    if not content.strip():\n        return []\n    reader = csv.DictReader(io.StringIO(content), delimiter=delimiter)\n    return [dict(row) for row in reader]",
        ),
        Append("tests/test_csvconf.py", text(r'''


def test_blank_content_is_empty_list():
    assert parse_csv("\n") == []
''')),
    ),
    commit(
        TOBIAS, "2023-06-02T21:47:00+02:00", "test(loaders): unknown extension raises ValueError",
        Write("tests/test_loaders.py", text(r'''
import pytest

from flatparse.loaders import load


def test_unknown_extension(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text("x = 1\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load(str(path))
''')),
    ),
    commit(
        TOBIAS, "2023-07-15T20:09:00+02:00", "docs(readme): add a troubleshooting note for Windows line endings",
        Replace(
            "README.md",
            "## License",
            "## Troubleshooting\n\nOn Windows, make sure config files are read as UTF-8; `load()` opens them that way already.\n\n## License",
        ),
    ),
    commit(
        TOBIAS, "2023-09-04T21:31:00+02:00", "fix(ini): raise a clear error on a stray ']' in a section header",
        Replace(
            "src/flatparse/ini.py",
            '            section = line[1:-1].strip()\n',
            '            section = line[1:-1].strip()\n            if "]" in section or "[" in section:\n                raise ValueError(f"bad section header: {raw!r}")\n',
        ),
        Append("tests/test_ini.py", text(r'''


def test_bad_section_header():
    import pytest

    with pytest.raises(ValueError):
        parse_ini("[a]b]\nx = 1\n")
''')),
    ),
)

PLATFORM = Platform(
    description="Read INI, CSV and simple YAML config files with one API.",
    url="https://git.example.com/tferber/flatparse",
    created_at="2021-02-11T20:40:00Z",
    stars=74,
    forks=19,
    open_issues=11,
    downloads_last_month=2630,
    maintainers=(
        Maintainer(TOBIAS, added_at="2021-02-11T20:40:00Z", account_created_at="2016-07-03T12:11:48Z"),
    ),
    branch_protection=False,
    required_reviews=0,
    signed_releases=False,
    recent_issues=(
        Issue(22, "Is this project still maintained?", "2023-11-20T09:14:03Z"),
        Issue(24, "PyYAML 6 compatibility / drop yaml.load", "2024-02-28T17:45:51Z"),
        Issue(27, "Any plans for a 0.5 release?", "2024-09-10T11:22:36Z"),
        Issue(29, "Looking for a maintainer - happy to help", "2025-05-16T20:03:19Z"),
    ),
)

SPEC = RepoSpec(name="flatparse", commits=COMMITS, platform=PLATFORM)
