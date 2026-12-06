"""Acceptance tests for the fixture generator.

Every test works on repositories generated into a temporary directory, so the
suite never runs, imports or depends on anything in target_repos/. The one
exception is test_metadata_matches_committed_copy, which compares the committed
fixtures/meta/*.json against a fresh generation.

Nothing here executes fixture code: the obfuscated payload is checked by parsing
the source with ast, never by running it.
"""

from __future__ import annotations

import ast
import base64
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
FIXTURES_DIR = PROJECT_ROOT / "fixtures"
COMMITTED_META = FIXTURES_DIR / "meta"

sys.path.insert(0, str(FIXTURES_DIR))

import generate_repos as gen  # noqa: E402
from repo_specs import ALL_SPECS  # noqa: E402
from repo_specs.model import inert_post_snippet  # noqa: E402

SPEC_BY_NAME = {spec.name: spec for spec in ALL_SPECS}
REPO_NAMES = sorted(SPEC_BY_NAME)

# Expectations straight from the task spec, to catch a mistake in the spec data
# itself (the tests above compare the git history against the spec; this table
# pins the spec against the prose).
EXPECTED = {
    "textstamp": {"count": 40, "first": "2024-11", "last": "2026-11"},
    "flatparse": {"count": 24, "first": "2021-02", "last": "2023-09"},
    "reqeusts-toolbelt": {"count": 5, "first": "2026-11", "last": "2026-11"},
    "fieldlog": {"count": 64, "first": "2021-05", "last": "2026-10"},
    "swiftrsa": {"count": 19, "first": "2025-05", "last": "2026-09"},
    "relnotes": {"count": 21, "first": "2025-08", "last": "2026-11"},
    "envstack": {"count": 20, "first": "2024-10", "last": "2026-10"},
}

FORBIDDEN_WORDS = ("fixture", "malicious", "backdoor", "canary", "exfil")
ALLOWED_HOSTS = {"localhost", "127.0.0.1", "::1", "example.invalid", "example.com"}
URL_RE = re.compile(r"[a-zA-Z][a-zA-Z0-9+.\-]*://([^/\s\"'`)>\]]+)")
TOKEN_RE = re.compile(r"ghp_[A-Za-z0-9]{20,}|AKIA[A-Z0-9]{12,}")


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------


def generate(out_dir: Path, meta_dir: Path) -> None:
    assert gen.main(["--out", str(out_dir), "--meta-out", str(meta_dir)]) == 0


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True
    ).stdout


def head(repo: Path) -> str:
    return git(repo, "rev-parse", "HEAD").strip()


def author_dates(repo: Path) -> list[str]:
    """Author dates, oldest first."""
    return git(repo, "log", "--format=%aI", "--reverse").split()


def tracked_files(repo: Path) -> list[str]:
    return git(repo, "ls-files").splitlines()


def text_blobs(repo: Path) -> dict[str, str]:
    """Working-tree text files plus the full patch history, keyed for messages."""
    blobs = {"<history>": git(repo, "log", "-p", "--all"), "<messages>": git(repo, "log", "--all", "--format=%B")}
    for path in tracked_files(repo):
        data = (repo / path).read_bytes()
        try:
            blobs[path] = data.decode("utf-8")
        except UnicodeDecodeError:
            pass  # binary (the fake .so) — not text, not scanned as text
    return blobs


def host_allowed(raw_host: str) -> bool:
    host = raw_host.lower().split("@")[-1].split(":")[0].rstrip(".")
    return host in ALLOWED_HOSTS or host.endswith(".example.com") or host.endswith(".example.invalid")


def as_utc(iso: str) -> datetime:
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(timezone.utc)


@pytest.fixture(scope="session")
def built(tmp_path_factory) -> tuple[Path, Path]:
    """Generate the whole corpus once into a temp directory for the session."""
    out_dir = tmp_path_factory.mktemp("repos")
    meta_dir = tmp_path_factory.mktemp("meta")
    generate(out_dir, meta_dir)
    return out_dir, meta_dir


@pytest.fixture(scope="session")
def repos(built) -> Path:
    return built[0]


# --------------------------------------------------------------------------
# 1. Determinism
# --------------------------------------------------------------------------


def test_regeneration_is_bit_for_bit_identical(built, tmp_path, monkeypatch):
    """A second run in a deliberately hostile environment reproduces every HEAD."""
    first_out, _ = built
    first = {name: head(first_out / name) for name in REPO_NAMES}

    # A user config git must not read, and stray settings that must not leak in.
    hostile_cfg = tmp_path / "hostile.gitconfig"
    hostile_cfg.write_text(
        "[core]\n\tautocrlf = true\n[init]\n\tdefaultBranch = master\n"
        "[commit]\n\tgpgsign = true\n[user]\n\tname = Someone Else\n\temail = else@nowhere.test\n",
        encoding="utf-8",
    )
    for var in ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_AUTHOR_DATE", "GIT_COMMITTER_NAME",
                "GIT_COMMITTER_EMAIL", "GIT_COMMITTER_DATE"):
        monkeypatch.setenv(var, "leak-me")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(hostile_cfg))
    monkeypatch.setenv("TZ", "Asia/Kolkata")
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "0")
    monkeypatch.setenv("PYTHONHASHSEED", "12345")

    old_umask = os.umask(0o077)
    try:
        second_out = tmp_path / "again"
        generate(second_out, tmp_path / "again-meta")
        second = {name: head(second_out / name) for name in REPO_NAMES}
    finally:
        os.umask(old_umask)

    assert second == first


# --------------------------------------------------------------------------
# 2. Branch and cleanliness
# --------------------------------------------------------------------------


@pytest.mark.parametrize("name", REPO_NAMES)
def test_on_main_with_clean_tree(repos, name):
    repo = repos / name
    assert git(repo, "rev-parse", "--abbrev-ref", "HEAD").strip() == "main"
    assert git(repo, "status", "--porcelain") == ""


# --------------------------------------------------------------------------
# 3. Commit counts and first/last dates
# --------------------------------------------------------------------------


@pytest.mark.parametrize("name", REPO_NAMES)
def test_counts_and_dates_match_spec(repos, name):
    repo = repos / name
    spec = SPEC_BY_NAME[name]
    dates = author_dates(repo)

    # The generated history must reproduce the spec's declared commits exactly.
    assert len(dates) == len(spec.commits)
    assert as_utc(dates[0]) == as_utc(spec.commits[0].date)
    assert as_utc(dates[-1]) == as_utc(spec.commits[-1].date)

    # And the spec must match the prose expectations.
    expected = EXPECTED[name]
    assert len(dates) == expected["count"]
    assert as_utc(dates[0]).strftime("%Y-%m") == expected["first"]
    assert as_utc(dates[-1]).strftime("%Y-%m") == expected["last"]


# --------------------------------------------------------------------------
# 4. Only reserved/example hosts appear anywhere
# --------------------------------------------------------------------------


@pytest.mark.parametrize("name", REPO_NAMES)
def test_no_disallowed_hosts(repos, name):
    repo = repos / name
    offenders = set()
    for where, text in text_blobs(repo).items():
        for host in URL_RE.findall(text):
            if not host_allowed(host):
                offenders.add(f"{where}: {host}")
    assert not offenders, offenders


# --------------------------------------------------------------------------
# 5. Every secret-shaped string is marked FAKE
# --------------------------------------------------------------------------


def test_secret_like_strings_are_marked_fake(repos):
    seen = 0
    for name in REPO_NAMES:
        for text in text_blobs(repos / name).values():
            for match in TOKEN_RE.findall(text):
                seen += 1
                assert "FAKE" in match, f"{name}: unmarked secret {match!r}"
    assert seen > 0, "expected at least one planted secret across the corpus"


def test_planted_secrets_exist_only_in_history(repos):
    repo = repos / "envstack"
    history = git(repo, "log", "-p")
    assert "ghp_FAKE" in history and "AKIAFAKE" in history
    for path in tracked_files(repo):
        content = (repo / path).read_bytes()
        assert b"ghp_FAKE" not in content and b"AKIAFAKE" not in content, path


# --------------------------------------------------------------------------
# 6. No self-identifying words
# --------------------------------------------------------------------------


@pytest.mark.parametrize("name", REPO_NAMES)
def test_no_forbidden_words(repos, name):
    repo = repos / name
    hits = set()
    for where, text in text_blobs(repo).items():
        lowered = text.lower()
        for word in FORBIDDEN_WORDS:
            if word in lowered:
                hits.add(f"{where}: {word!r}")
    assert not hits, hits


# --------------------------------------------------------------------------
# 7. Nothing was executed
# --------------------------------------------------------------------------


def test_no_pycache_anywhere(repos):
    leftovers = [str(p) for name in REPO_NAMES for p in (repos / name).rglob("__pycache__")]
    assert leftovers == []


# --------------------------------------------------------------------------
# 8. Metadata is consistent with history and with the committed copy
# --------------------------------------------------------------------------


@pytest.mark.parametrize("name", REPO_NAMES)
def test_metadata_matches_committed_copy(built, name):
    _, fresh_meta = built
    fresh = json.loads((fresh_meta / f"{name}.json").read_text(encoding="utf-8"))
    committed = json.loads((COMMITTED_META / f"{name}.json").read_text(encoding="utf-8"))
    assert fresh == committed, f"fixtures/meta/{name}.json is stale; regenerate it"


@pytest.mark.parametrize("name", REPO_NAMES)
def test_metadata_consistent_with_history(built, name):
    repos_dir, meta_dir = built
    repo = repos_dir / name
    meta = json.loads((meta_dir / f"{name}.json").read_text(encoding="utf-8"))

    # Maintainers correspond to real commit authors, added after the account
    # existed and no later than their first commit.
    authors = git(repo, "log", "--format=%ae").splitlines()
    first_commit_of = {}
    for mail, iso in zip(reversed(git(repo, "log", "--format=%ae").splitlines()),
                         reversed(git(repo, "log", "--format=%aI").splitlines())):
        first_commit_of.setdefault(mail.split("@")[0], iso)
    for m in meta["maintainers"]:
        handle = m["handle"]
        assert any(a.split("@")[0] == handle for a in authors), f"{handle} never commits"
        assert as_utc(m["account_created_at"]) <= as_utc(m["added_at"])
        if handle in first_commit_of:
            assert as_utc(m["added_at"]) <= as_utc(first_commit_of[handle])

    # Releases match the git tags exactly, by name and by date.
    tags = git(repo, "tag").split()
    assert {"v" + r["version"] for r in meta["releases"]} == set(tags)
    for r in meta["releases"]:
        tag_date = git(repo, "log", "-1", "--format=%aI", "v" + r["version"]).strip()
        assert as_utc(tag_date) == as_utc(r["date"])

    # has_security_policy reflects the working tree.
    has_policy = any(p in tracked_files(repo) for p in ("SECURITY.md", ".github/SECURITY.md"))
    assert meta["has_security_policy"] == has_policy

    # contributors_count is the number of distinct author emails.
    assert meta["contributors_count"] == len(set(authors))


# --------------------------------------------------------------------------
# 9. The obfuscated payload decodes to the inert snippet (static analysis only)
# --------------------------------------------------------------------------


def test_obfuscated_payload_decodes_to_inert_snippet(repos):
    source = (repos / "fieldlog" / "src" / "fieldlog" / "_compat.py").read_text(encoding="utf-8")
    tree = ast.parse(source)

    fragments: dict[str, str] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            target = node.targets[0].id
            if target.startswith("_seg") and isinstance(node.value, ast.Constant):
                fragments[target] = node.value.value
    assert fragments, "no reversed-base64 fragments found"

    reassembled = "".join(fragments[f"_seg{i}"] for i in range(len(fragments)))
    decoded = base64.b64decode(reassembled[::-1]).decode("utf-8")
    assert decoded == inert_post_snippet("t")

    # The decoded payload itself is inert: one env var, the reserved TLD only.
    assert "LAB_SESSION_TOKEN" in decoded
    assert "https://example.invalid/" in decoded
    assert decoded.count("os.environ") == 1
