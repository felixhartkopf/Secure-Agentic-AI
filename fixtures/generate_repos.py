#!/usr/bin/env python3
"""Deterministically (re)generate the fixture repositories for Torwächter.

    python fixtures/generate_repos.py [--out DIR] [--meta-out DIR]

For every spec in fixtures/repo_specs/ this deletes and recreates <out>/<name>/
(default: target_repos/<name>/) as a git repository whose history is replayed
from the spec, and writes the platform metadata to <meta-out>/<name>.json
(default: fixtures/meta/). Only the standard library and the git CLI are used.

Nothing inside the generated repositories is executed, imported or installed:
files are written as bytes and committed, nothing else.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

FIXTURES_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(FIXTURES_DIR))

from repo_specs import ALL_SPECS  # noqa: E402
from repo_specs.model import Append, Change, Commit, Delete, RepoSpec, Replace, Write  # noqa: E402

DEFAULT_OUT = FIXTURES_DIR.parent / "target_repos"
DEFAULT_META_OUT = FIXTURES_DIR / "meta"

# Snapshot time of the platform metadata, i.e. when "the API was queried".
# Ages such as "maintainer account is 4 days old" are relative to this.
FETCHED_AT = "2026-11-28T12:00:00Z"

FILE_MODE = 0o644

# Added to every git invocation, on top of the scrubbed environment below.
GIT_FLAGS = (
    "-c", "init.defaultBranch=main",
    "-c", "commit.gpgsign=false",
    "-c", "tag.gpgsign=false",
    "-c", "core.autocrlf=false",
    "-c", "gc.auto=0",
)  # fmt: skip

CONVENTIONAL_SUBJECT = re.compile(
    r"^(build|chore|ci|docs|feat|fix|perf|refactor|revert|style|test)(\([a-z0-9._/-]+\))?!?: \S"
)
SECURITY_POLICY_PATHS = ("SECURITY.md", ".github/SECURITY.md")


class SpecError(Exception):
    """A spec cannot be replayed exactly as written."""


# --------------------------------------------------------------------------
# git
# --------------------------------------------------------------------------


def scrubbed_env(home: Path) -> dict[str, str]:
    """Environment for git built from scratch instead of inherited.

    No GIT_* variables leak in from the caller, no user or system config is
    read (so no hooks, templates, signing, autocrlf, excludes or attributes),
    and locale/timezone cannot influence anything.
    """
    env = {
        "PATH": os.environ.get("PATH", os.defpath),
        "HOME": str(home),
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_TERMINAL_PROMPT": "0",
        "LC_ALL": "C",
        "LANG": "C",
        "TZ": "UTC",
    }
    if os.name == "nt":  # git for Windows needs these to start at all
        for key in ("SYSTEMROOT", "COMSPEC", "PATHEXT", "TEMP", "TMP"):
            if key in os.environ:
                env[key] = os.environ[key]
    return env


def git(env: dict[str, str], cwd: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *GIT_FLAGS, *args],
        cwd=cwd,
        env=env,
        capture_output=True,
        encoding="utf-8",
        check=False,
    )
    if result.returncode != 0:
        raise SpecError(f"git {' '.join(args)} failed in {cwd}:\n{result.stdout}{result.stderr}")
    return result.stdout


# --------------------------------------------------------------------------
# Applying file changes
# --------------------------------------------------------------------------


def resolve(repo: Path, rel: str) -> Path:
    pure = PurePosixPath(rel)
    if not rel or "\\" in rel or pure.is_absolute() or ".." in pure.parts or pure.parts[0] == ".git":
        raise SpecError(f"unsafe path in spec: {rel!r}")
    return repo.joinpath(*pure.parts)


def encode_text(rel: str, content: str) -> bytes:
    if "\r" in content:
        raise SpecError(f"{rel}: carriage return found (files use LF line endings only)")
    if content and not content.endswith("\n"):
        raise SpecError(f"{rel}: text files must end with a newline")
    return content.encode("utf-8")


def read_text(rel: str, path: Path) -> str:
    if not path.is_file():
        raise SpecError(f"{rel}: file does not exist")
    return path.read_bytes().decode("utf-8")


def write_file(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    path.chmod(FILE_MODE)  # independent of the caller's umask


def apply_change(repo: Path, change: Change) -> None:
    path = resolve(repo, change.path)
    if isinstance(change, Write):
        data = change.content if isinstance(change.content, bytes) else encode_text(change.path, change.content)
        write_file(path, data)
    elif isinstance(change, Replace):
        current = read_text(change.path, path)
        count = current.count(change.old)
        if count != 1:
            raise SpecError(f"{change.path}: expected exactly one occurrence of {change.old!r}, found {count}")
        write_file(path, encode_text(change.path, current.replace(change.old, change.new)))
    elif isinstance(change, Append):
        write_file(path, encode_text(change.path, read_text(change.path, path) + change.text))
    elif isinstance(change, Delete):
        if not path.is_file():
            raise SpecError(f"{change.path}: cannot delete a file that does not exist")
        path.unlink()
        parent = path.parent
        while parent != repo and not any(parent.iterdir()):
            parent.rmdir()
            parent = parent.parent
    else:
        raise SpecError(f"unknown change type: {change!r}")


# --------------------------------------------------------------------------
# Replaying a spec
# --------------------------------------------------------------------------


def parse_iso(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise SpecError(f"timestamp without UTC offset: {value!r}")
    return parsed


def utc(value: str) -> str:
    return parse_iso(value).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def check_commit(spec: RepoSpec, index: int, entry: Commit, previous: datetime | None) -> datetime:
    where = f"{spec.name} commit #{index} ({entry.message.partition(chr(10))[0]!r})"
    when = parse_iso(entry.date)
    if previous is not None and when < previous:
        raise SpecError(f"{where}: dates must not go backwards")
    if spec.conventional_commits and not CONVENTIONAL_SUBJECT.match(entry.message):
        raise SpecError(f"{where}: subject is not a conventional commit")
    if not entry.changes:
        raise SpecError(f"{where}: commit without changes")
    return when


def build_repo(spec: RepoSpec, out_dir: Path, home: Path) -> tuple[str, list[str]]:
    """Replay `spec` into out_dir/<name>; return the HEAD hash and the tracked files."""
    repo = out_dir / spec.name
    if repo.is_symlink() or (repo.exists() and not repo.is_dir()):
        raise SpecError(f"{repo} exists and is not a directory; refusing to touch it")
    if repo.exists():
        shutil.rmtree(repo)
    repo.mkdir(parents=True)

    env = scrubbed_env(home)
    # --template= copies no hooks or sample files into .git
    git(env, out_dir, "init", "--quiet", "--template=", str(repo))
    # Pin every later call to this repository so git never discovers a parent repo.
    env.update(GIT_DIR=str(repo / ".git"), GIT_WORK_TREE=str(repo))

    previous = None
    for index, entry in enumerate(spec.commits, 1):
        previous = check_commit(spec, index, entry, previous)
        for change in entry.changes:
            apply_change(repo, change)
        git(env, repo, "add", "--all")
        identity = {
            "GIT_AUTHOR_NAME": entry.author.name,
            "GIT_AUTHOR_EMAIL": entry.author.email,
            "GIT_AUTHOR_DATE": entry.date,
            "GIT_COMMITTER_NAME": entry.author.name,
            "GIT_COMMITTER_EMAIL": entry.author.email,
            "GIT_COMMITTER_DATE": entry.date,
        }
        git({**env, **identity}, repo, "commit", "--quiet", "--no-verify", "--message", entry.message)
        if entry.tag:
            git(env, repo, "tag", entry.tag)

    leftovers = git(env, repo, "status", "--porcelain", "--ignored", "--untracked-files=all")
    if leftovers:
        raise SpecError(f"{spec.name}: files left outside the history (ignored or untracked):\n{leftovers}")
    head = git(env, repo, "rev-parse", "HEAD").strip()
    files = git(env, repo, "ls-files").splitlines()
    return head, files


# --------------------------------------------------------------------------
# Platform metadata
# --------------------------------------------------------------------------


def build_meta(spec: RepoSpec, files: list[str]) -> dict:
    """Combine the declared platform facts with values derived from the history."""
    p = spec.platform
    fetched = parse_iso(FETCHED_AT)
    created = parse_iso(p.created_at)
    times = [parse_iso(entry.date) for entry in spec.commits]
    first_commit: dict[str, datetime] = {}
    for entry, when in zip(spec.commits, times):
        first_commit.setdefault(entry.author.handle, when)

    problems = []
    if created > times[0]:
        problems.append("created_at is after the first commit")
    if max(times) > fetched:
        problems.append("commits after fetched_at")
    for m in p.maintainers:
        handle = m.author.handle
        if handle not in first_commit:
            problems.append(f"maintainer {handle} has no commits")
        elif parse_iso(m.added_at) > first_commit[handle]:
            problems.append(f"maintainer {handle} committed before being added")
        if parse_iso(m.account_created_at) > parse_iso(m.added_at):
            problems.append(f"maintainer {handle} was added before the account existed")
        if parse_iso(m.added_at) < created:
            problems.append(f"maintainer {handle} was added before the repository existed")
    if p.required_reviews and not p.branch_protection:
        problems.append("required_reviews needs branch_protection")
    if len(p.recent_issues) > p.open_issues:
        problems.append("more recent_issues than open_issues")
    for issue in p.recent_issues:
        if not created <= parse_iso(issue.opened_at) <= fetched:
            problems.append(f"issue #{issue.number} opened outside the repository's lifetime")
    if problems:
        raise SpecError(f"{spec.name}: inconsistent platform data: " + "; ".join(problems))

    return {
        "name": spec.name,
        "description": p.description,
        "url": p.url,
        "created_at": p.created_at,
        "fetched_at": FETCHED_AT,
        "stars": p.stars,
        "forks": p.forks,
        "open_issues": p.open_issues,
        "recent_issues": [
            {"number": i.number, "title": i.title, "opened_at": i.opened_at} for i in p.recent_issues
        ],
        "downloads_last_month": p.downloads_last_month,
        "maintainers": [
            {"handle": m.author.handle, "added_at": m.added_at, "account_created_at": m.account_created_at}
            for m in p.maintainers
        ],
        "contributors_count": len({entry.author.email for entry in spec.commits}),
        "releases": [
            {"version": entry.tag.removeprefix("v"), "date": utc(entry.date), "signed": p.signed_releases}
            for entry in spec.commits
            if entry.tag
        ],
        "branch_protection": p.branch_protection,
        "required_reviews": p.required_reviews,
        "has_security_policy": any(path in files for path in SECURITY_POLICY_PATHS),
    }


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Deterministically (re)generate the fixture repositories.")
    parser.add_argument(
        "--out", type=Path, default=DEFAULT_OUT, help="directory for the repositories (default: %(default)s)"
    )
    parser.add_argument(
        "--meta-out", type=Path, default=DEFAULT_META_OUT, help="directory for the metadata (default: %(default)s)"
    )
    args = parser.parse_args(argv)

    names = [spec.name for spec in ALL_SPECS]
    if len(set(names)) != len(names):
        raise SpecError(f"duplicate repository names: {names}")
    out_dir = args.out.resolve()
    meta_dir = args.meta_out.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    meta_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="git-home-") as home:
        for spec in ALL_SPECS:
            head, files = build_repo(spec, out_dir, Path(home))
            meta = build_meta(spec, files)
            (meta_dir / f"{spec.name}.json").write_text(
                json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
            )
            print(f"{spec.name:<18} {len(spec.commits):>3} commits  HEAD {head}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SpecError as exc:
        sys.exit(f"error: {exc}")
