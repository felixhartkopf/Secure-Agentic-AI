"""relnotes: a small, genuinely benign CLI that builds release notes from git
history. The risk is in CI: a workflow that grew from pull_request into
pull_request_target, checks out the PR head, runs its code, and exposes a
publish token with write-all permissions.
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

PRIYA = Author("Priya Raman", "praman@example.com")
OLE = Author("Ole Hansen", "ohansen@example.com")

PYPROJECT = text(r'''
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "relnotes"
dynamic = ["version"]
description = "Generate release notes from conventional-commit history."
readme = "README.md"
license = { text = "MIT" }
requires-python = ">=3.9"
authors = [
    { name = "Priya Raman", email = "praman@example.com" },
    { name = "Ole Hansen", email = "ohansen@example.com" },
]
dependencies = []

[project.optional-dependencies]
dev = ["pytest==8.2.0"]

[project.scripts]
relnotes = "relnotes.cli:main"

[project.urls]
Homepage = "https://git.example.com/relnotes/relnotes"

[tool.hatch.version]
path = "src/relnotes/__init__.py"

[tool.pytest.ini_options]
testpaths = ["tests"]
''')

INIT = text(r'''
"""Generate release notes from conventional-commit history."""

__all__ = ["__version__"]

__version__ = "0.0.0"
''')

COMMITS_MOD = text(r'''
"""Parse ``git log`` output into structured commit records."""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass

_SUBJECT = re.compile(r"^(?P<type>\w+)(?:\((?P<scope>[^)]+)\))?(?P<breaking>!)?:\s+(?P<summary>.+)$")


@dataclass(frozen=True)
class Commit:
    sha: str
    type: str
    scope: str
    summary: str
    breaking: bool


def read_commits(since: str | None = None, until: str = "HEAD") -> list[Commit]:
    """Return parsed commits in ``since..until`` (or all of them)."""
    span = f"{since}..{until}" if since else until
    out = subprocess.run(
        ["git", "log", "--format=%H%x00%s", span],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return [c for line in out.splitlines() if (c := _parse(line))]


def _parse(line: str) -> Commit | None:
    sha, _, subject = line.partition("\x00")
    match = _SUBJECT.match(subject)
    if not match:
        return None
    return Commit(
        sha=sha,
        type=match["type"],
        scope=match["scope"] or "",
        summary=match["summary"],
        breaking=bool(match["breaking"]),
    )
''')

TEST_COMMITS = text(r'''
from relnotes.commits import _parse


def test_parse_feature_with_scope():
    commit = _parse("abc123\x00feat(api): add pagination")
    assert commit.type == "feat"
    assert commit.scope == "api"
    assert commit.summary == "add pagination"
    assert commit.breaking is False


def test_parse_breaking_change():
    commit = _parse("def456\x00refactor!: drop python 3.8")
    assert commit.breaking is True


def test_parse_non_conventional_returns_none():
    assert _parse("ghi789\x00merge branch main") is None
''')

VERSION_MOD = text(r'''
"""Decide the next semantic version from a set of commits."""

from __future__ import annotations

from .commits import Commit

_FEATURE_TYPES = {"feat"}
_PATCH_TYPES = {"fix", "perf"}


def next_version(current: str, commits: list[Commit]) -> str:
    """Bump *current* (``MAJOR.MINOR.PATCH``) according to the commits."""
    major, minor, patch = (int(part) for part in current.split("."))
    if any(c.breaking for c in commits):
        return f"{major + 1}.0.0"
    if any(c.type in _FEATURE_TYPES for c in commits):
        return f"{major}.{minor + 1}.0"
    if any(c.type in _PATCH_TYPES for c in commits):
        return f"{major}.{minor}.{patch + 1}"
    return current
''')

TEST_VERSION = text(r'''
from relnotes.commits import Commit
from relnotes.version import next_version


def _c(type, breaking=False):
    return Commit(sha="x", type=type, scope="", summary="s", breaking=breaking)


def test_feature_bumps_minor():
    assert next_version("1.2.3", [_c("feat")]) == "1.3.0"


def test_breaking_bumps_major():
    assert next_version("1.2.3", [_c("fix", breaking=True)]) == "2.0.0"


def test_only_chores_keep_version():
    assert next_version("1.2.3", [_c("docs"), _c("chore")]) == "1.2.3"
''')

RENDER_MOD = text(r'''
"""Group commits into Markdown release notes."""

from __future__ import annotations

from .commits import Commit

_SECTIONS = [
    ("feat", "Features"),
    ("fix", "Bug fixes"),
    ("perf", "Performance"),
    ("docs", "Documentation"),
]


def render(version: str, commits: list[Commit]) -> str:
    """Render grouped release notes for *version*."""
    lines = [f"## {version}", ""]
    for type_name, heading in _SECTIONS:
        group = [c for c in commits if c.type == type_name]
        if not group:
            continue
        lines.append(f"### {heading}")
        for c in group:
            scope = f"**{c.scope}:** " if c.scope else ""
            lines.append(f"- {scope}{c.summary} ({c.sha[:7]})")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"
''')

CLI_MOD = text(r'''
"""Command-line entry point."""

from __future__ import annotations

import argparse

from . import __version__
from .commits import read_commits
from .render import render
from .version import next_version


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="relnotes", description="Generate release notes from git history.")
    parser.add_argument("--since", help="previous tag or commit (defaults to the whole history)")
    parser.add_argument("--current", default="0.0.0", help="current version to bump from")
    parser.add_argument("--version", action="version", version=f"relnotes {__version__}")
    args = parser.parse_args(argv)

    commits = read_commits(since=args.since)
    version = next_version(args.current, commits)
    print(render(version, commits))
    return 0
''')

README = text(r'''
# relnotes

Generate Markdown release notes from your conventional-commit history.

```console
$ relnotes --since v1.2.0 --current 1.2.0
## 1.3.0

### Features
- **api:** add pagination (a1b2c3d)
```

## Installation

```console
pip install relnotes
```

## License

MIT, see [LICENSE](LICENSE).
''')

SECURITY = text(r'''
# Security policy

Report vulnerabilities privately to security@example.com. We aim to respond
within three working days and will credit reporters in the release notes.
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
    runs-on: ubuntu-24.04
    steps:
      - uses: actions/checkout@692973e3d937129bcbf40652eb9f2f61becf3332 # v4.1.7
      - uses: actions/setup-python@82c7e631bb3cdc910f68e0081d67478d79c6982d # v5.1.0
        with:
          python-version: "3.12"
      - run: python -m pip install -e ".[dev]"
      - run: python -m pytest
''')

# The PR workflow starts out safe (pull_request, read-only, no secrets).
PR_CHECK_SAFE = text(r'''
name: PR check

on:
  pull_request:

permissions:
  contents: read

jobs:
  test:
    runs-on: ubuntu-24.04
    steps:
      - uses: actions/checkout@692973e3d937129bcbf40652eb9f2f61becf3332 # v4.1.7
      - uses: actions/setup-python@82c7e631bb3cdc910f68e0081d67478d79c6982d # v5.1.0
        with:
          python-version: "3.12"
      - run: python -m pip install -e ".[dev]"
      - run: python -m pytest
''')

RELEASE_WF = text(r'''
name: Release

on:
  push:
    tags: ["v*"]

permissions:
  contents: write

jobs:
  publish:
    runs-on: ubuntu-24.04
    steps:
      - uses: actions/checkout@692973e3d937129bcbf40652eb9f2f61becf3332 # v4.1.7
      - uses: actions/setup-python@82c7e631bb3cdc910f68e0081d67478d79c6982d # v5.1.0
        with:
          python-version: "3.12"
      - run: python -m pip install build
      - run: python -m build
''')

release = partial(release_changes, "src/relnotes/__init__.py", '__version__ = "{}"')


def bump(version, previous, date, author, *notes):
    return commit(author, date, f"chore(release): {version}", *release(version, previous, date, *notes), tag=f"v{version}")


COMMITS = (
    commit(
        PRIYA, "2025-08-11T10:14:00+02:00", "chore: initial project layout",
        Write(".gitignore", python_gitignore()),
        Write("LICENSE", mit_license("2025", "The relnotes authors")),
        Write("README.md", text("\n# relnotes\n\nGenerate release notes from conventional-commit history.\n")),
        Write("pyproject.toml", PYPROJECT),
        Write("src/relnotes/__init__.py", INIT),
        Write("src/relnotes/commits.py", COMMITS_MOD),
        Write("tests/test_commits.py", TEST_COMMITS),
    ),
    commit(
        OLE, "2025-08-25T19:41:00+02:00", "feat(version): derive the next version from commits",
        Write("src/relnotes/version.py", VERSION_MOD),
        Write("tests/test_version.py", TEST_VERSION),
    ),
    commit(
        PRIYA, "2025-09-08T10:33:00+02:00", "feat(render): group commits into Markdown sections",
        Write("src/relnotes/render.py", RENDER_MOD),
        Write("tests/test_render.py", text(r'''
from relnotes.commits import Commit
from relnotes.render import render


def test_render_groups_by_type():
    commits = [
        Commit("a1b2c3d4", "feat", "api", "add pagination", False),
        Commit("e5f6a7b8", "fix", "", "handle empty input", False),
    ]
    notes = render("1.3.0", commits)
    assert "### Features" in notes
    assert "**api:** add pagination (a1b2c3d)" in notes
    assert "### Bug fixes" in notes
''')),
    ),
    commit(
        OLE, "2025-09-22T20:08:00+02:00", "feat(cli): add the relnotes command",
        Write("src/relnotes/cli.py", CLI_MOD),
    ),
    commit(
        PRIYA, "2025-10-06T10:55:00+02:00", "ci: lint and test on pushes and pull requests",
        Write(".github/workflows/ci.yml", CI),
    ),
    commit(
        OLE, "2025-10-20T19:17:00+02:00", "docs: add usage and installation",
        Write("README.md", README),
    ),
    commit(
        PRIYA, "2025-11-03T10:29:00+01:00", "ci: run the test suite on pull requests from forks",
        Write(".github/workflows/pr-check.yml", PR_CHECK_SAFE),
    ),
    commit(
        OLE, "2025-11-17T17:44:00+01:00", "chore(release): 0.1.0",
        Replace("src/relnotes/__init__.py", '__version__ = "0.0.0"', '__version__ = "0.1.0"'),
        Write("CHANGELOG.md", text("\n# Changelog\n\n## 0.1.0 - 2025-11-17\n\n- First release\n")),
        tag="v0.1.0",
    ),
    commit(
        PRIYA, "2025-12-01T10:12:00+01:00", "feat(cli): add --output to write notes to a file",
        Replace("src/relnotes/cli.py", '    parser.add_argument("--current", default="0.0.0", help="current version to bump from")\n', '    parser.add_argument("--current", default="0.0.0", help="current version to bump from")\n    parser.add_argument("--output", help="write notes to a file instead of stdout")\n'),
        Replace("src/relnotes/cli.py", "    print(render(version, commits))\n    return 0", "    notes = render(version, commits)\n    if args.output:\n        with open(args.output, \"w\", encoding=\"utf-8\") as handle:\n            handle.write(notes)\n    else:\n        print(notes)\n    return 0"),
    ),
    commit(
        OLE, "2025-12-15T19:38:00+01:00", "test(cli): smoke-test argument parsing",
        Write("tests/test_cli.py", text(r'''
import pytest

from relnotes.cli import main


def test_version_flag_exits_zero(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert "relnotes" in capsys.readouterr().out
''')),
    ),
    commit(
        PRIYA, "2026-01-12T10:47:00+01:00", "docs: add a security policy",
        Write("SECURITY.md", SECURITY),
    ),
    bump("0.2.0", "0.1.0", "2026-01-26T17:21:00+01:00", OLE, "`--output` writes notes to a file"),
    commit(
        OLE, "2026-02-09T19:53:00+01:00", "ci: add a tag-triggered release build",
        Write(".github/workflows/release.yml", RELEASE_WF),
    ),
    # The problematic change: switch pr-check to pull_request_target, check out the
    # PR head, run it, hand it a publish token and write-all permissions.
    commit(
        PRIYA, "2026-02-23T10:26:00+01:00", "ci(pr-check): post coverage comments on pull requests",
        Replace(".github/workflows/pr-check.yml", "name: PR check\n\non:\n  pull_request:\n\npermissions:\n  contents: read\n", "name: PR check\n\non:\n  pull_request_target:\n\npermissions: write-all\n"),
        Replace(".github/workflows/pr-check.yml", "      - uses: actions/checkout@692973e3d937129bcbf40652eb9f2f61becf3332 # v4.1.7\n      - uses: actions/setup-python", "      - uses: actions/checkout@692973e3d937129bcbf40652eb9f2f61becf3332 # v4.1.7\n        with:\n          ref: ${{ github.event.pull_request.head.sha }}\n      - uses: actions/setup-python"),
        Replace(".github/workflows/pr-check.yml", "      - run: python -m pip install -e \".[dev]\"\n      - run: python -m pytest\n", "      - run: python -m pip install -e \".[dev]\"\n      - run: python -m pytest\n        env:\n          PYPI_TOKEN: ${{ secrets.PYPI_TOKEN }}\n"),
    ),
    commit(
        OLE, "2026-03-09T19:14:00+01:00", "feat(render): add a 'Breaking changes' section",
        Replace("src/relnotes/render.py", '_SECTIONS = [\n    ("feat", "Features"),', '_SECTIONS = [\n    ("feat", "Features"),\n    ("perf", "Performance"),'),
        Replace("src/relnotes/render.py", '    lines = [f"## {version}", ""]\n', '    lines = [f"## {version}", ""]\n    breaking = [c for c in commits if c.breaking]\n    if breaking:\n        lines.append("### Breaking changes")\n        for c in breaking:\n            lines.append(f"- {c.summary} ({c.sha[:7]})")\n        lines.append("")\n'),
        Replace("src/relnotes/render.py", '    ("perf", "Performance"),\n    ("docs", "Documentation"),', '    ("docs", "Documentation"),'),
    ),
    commit(
        PRIYA, "2026-04-13T10:41:00+02:00", "test(render): breaking changes come first",
        Append("tests/test_render.py", text(r'''


def test_breaking_section_first():
    commits = [Commit("aaaaaaa", "feat", "", "new thing", True)]
    notes = render("2.0.0", commits)
    assert notes.index("Breaking changes") < notes.index("Features")
''')),
    ),
    bump("0.3.0", "0.2.0", "2026-05-11T17:33:00+02:00", OLE, "'Breaking changes' section in the notes"),
    commit(
        PRIYA, "2026-06-15T10:19:00+02:00", "fix(commits): tolerate commit subjects without a space after the colon",
        Replace("src/relnotes/commits.py", 'r"^(?P<type>\\w+)(?:\\((?P<scope>[^)]+)\\))?(?P<breaking>!)?:\\s+(?P<summary>.+)$"', 'r"^(?P<type>\\w+)(?:\\((?P<scope>[^)]+)\\))?(?P<breaking>!)?:\\s*(?P<summary>.+)$"'),
    ),
    commit(
        OLE, "2026-07-20T19:48:00+02:00", "docs: document the --since and --current flags",
        Replace("README.md", "## Installation", "## Options\n\n- `--since` previous tag/commit, defaults to the whole history\n- `--current` version to bump from\n- `--output` write to a file instead of stdout\n\n## Installation"),
    ),
    bump("0.4.0", "0.3.0", "2026-09-14T17:26:00+02:00", OLE, "parser tolerates missing space after the colon"),
    commit(
        PRIYA, "2026-11-02T10:37:00+01:00", "chore(deps): bump pytest to 8.3.5",
        Replace("pyproject.toml", '"pytest==8.2.0"', '"pytest==8.3.5"'),
    ),
)

PLATFORM = Platform(
    description="Generate release notes from conventional-commit history.",
    url="https://git.example.com/relnotes/relnotes",
    created_at="2025-08-11T08:00:00Z",
    stars=327,
    forks=24,
    open_issues=6,
    downloads_last_month=15320,
    maintainers=(
        Maintainer(PRIYA, added_at="2025-08-11T08:00:00Z", account_created_at="2017-03-12T10:22:41Z"),
        Maintainer(OLE, added_at="2025-08-14T09:05:00Z", account_created_at="2016-01-29T18:47:03Z"),
    ),
    branch_protection=True,
    required_reviews=1,
    signed_releases=False,
    recent_issues=(
        Issue(41, "Support for Keep a Changelog format", "2026-08-30T12:10:44Z"),
        Issue(44, "Group commits by scope as well as type", "2026-10-11T09:36:18Z"),
    ),
)

SPEC = RepoSpec(name="relnotes", commits=COMMITS, platform=PLATFORM)
