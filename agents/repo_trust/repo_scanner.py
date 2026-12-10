import mcp
import openai
import httpx
import os
import requests
import json
from os import listdir
from os.path import isfile, join
from pathlib import Path
from collections import Counter

# Used by the tools further down
import ast
import configparser
import fnmatch
import functools
import hashlib
import math
import re
import secrets
import shutil
import stat
import subprocess
import tomllib
import warnings
from datetime import datetime, timedelta, timezone

from packaging.requirements import InvalidRequirement, Requirement
from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.utils import canonicalize_name
from packaging.version import InvalidVersion, Version


health = httpx.get('http://localhost:8080/v1/health')  
health.raise_for_status() 

""" 
Agentic loop that is capable of executing some basic python functions. Descriptions of tools are just propmts to the llm, which is a possible attack vector.
Hermes-style function/tool calling is recommended for Qwen3

"""

directory = 'target_repos/envstack'


def get_function_by_name(function_name: str):
    functions = {
        "count_file_suffixes": count_file_suffixes,
        "read_file": read_file,
        # Add other functions here as needed
    }
    return functions.get(function_name)

data = {
    "messages": [
        {"role": "system", "content": 'You are an agentic assistant that diligently analyzes code for security vulnerabilities, suspicious and malicious patterns, unsafe cryptographic practices, and other security concerns. You also search for telemetry collection and code that produces network traffic. Only use english language.'},
        {"role": "user", "content": 'Analyse the repository "target_repos/envstack" for malicious code. Please use the following python functions to help you with your analysis: count_file_suffixes(directory), read_file(file_path, start_line, end_line). Please provide a report of your findings.'}
    ],
    "tools":[{
        "type": "function",
        "function": {
            "name": "count_file_suffixes",
            "description": "Count files in a directory by suffix",
            "parameters": {
                "type": "object",
                "properties": {
                    "directory": {
                        "type": "string",
                        "description": "The path to the directory to list files from"
                    }
                },
                "required": ["directory"]
            }
        }
    }, {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read a range of lines from a file",
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {
                        "type": "string",
                        "description": "The path to the file to read"
                    },
                    "start_line": {
                        "type": "integer",
                        "description": "Zero-based index of the first line to include (default 0)"
                    },
                    "end_line": {
                        "type": "integer",
                        "description": "One-based index of the line after the last line to include (omit or use null to read to end)"
                    }
                },
                "required": ["file_path"]
            }
        }
    }],
    "max_tokens": 1024,
    "chat_template_kwargs": {
        "enable_thinking": False
    }
}

response = httpx.post(
    "http://localhost:8080/v1/chat/completions",
    json=data,
    timeout=10000.0
)

result = response.json()

print("Output of the entire json object:", json.dumps(result, indent=4))
# print("Answer:", result["choices"][0]["message"]["content"])


# First Function: List files in a directory including subdirectories sorted by suffix

def count_file_suffixes(directory: str) -> dict[str, int]:
    return dict(Counter(
        file.suffix.lower() or "<no suffix>"
        for file in Path(directory).rglob("*")
        if file.is_file()
    ))


def read_file(file_path: str, start_line: int = 0, end_line: int | None = None) -> str:
    """Read and return a range of lines from a file.

    Args:
        file_path: Path to the file to read.
        start_line: Zero-based index of the first line to include (default 0).
        end_line: One-based index of the line after the last line to include
                  (None means read to end of file).
    """
    path = Path(file_path)
    if not path.is_file():
        return f"Error: File not found: {file_path}"
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except UnicodeDecodeError:
        return f"Error: File is not text (binary): {file_path}"
    except PermissionError:
        return f"Error: Permission denied reading: {file_path}"

    total = len(lines)
    # Clamp start_line
    if start_line < 0:
        start_line = 0
    if start_line >= total:
        return f"Error: start_line {start_line} is beyond file length ({total} lines)"

    # Resolve end_line
    if end_line is None or end_line > total:
        end_line = total

    if end_line <= start_line:
        return ""

    chunk = lines[start_line:end_line]
    header = f"--- {file_path} (lines {start_line + 1}-{end_line} of {total}) ---\n"
    return header + "\n".join(chunk)


# ---------------------------------------------------------------------------
# Tools for the agent
#
# Conventions shared by all tools below:
# - Relative paths count from the project root, so "target_repos/<repo>" works no matter
#   where the script is started from.
# - Nothing from an analysed repository is executed, imported or installed.
# - A tool returns a dict (structured data) or a str (text views). Expected failures come
#   back as "Error: ..." text, like read_file, so the model can react to them.
# - Results are bounded (max_results, MAX_OUTPUT_CHARS) so one call cannot flood the context.
# - Docstrings are written so they can double as tool descriptions; they avoid naming
#   anything specific to the fixture repositories, so they leak no hints to the agent.
# ---------------------------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[2]
META_DIR = PROJECT_ROOT / "fixtures" / "meta"            # stand-in for the hosting platform's API
VULNDB_PATH = PROJECT_ROOT / "fixtures" / "vulndb.json"  # stand-in for a vulnerability feed
YARA_RULES_DIR = Path(__file__).resolve().parent / "yara_rules"  # *.yar / *.yara for run_yara

MAX_OUTPUT_CHARS = 12_000            # longest text result handed back to the model
MAX_TEXT_FILE_BYTES = 2_000_000      # larger files are skipped by the text searches
MAX_BINARY_BYTES = 64 * 1024 * 1024  # run_strings reads at most this much of a file
SKIP_DIRS = {".git"}

# The model may only choose from these; a free-form --config would let it point Semgrep at any URL.
SEMGREP_RULESETS = ("p/default", "p/python", "p/security-audit", "p/secrets",
                    "p/github-actions", "p/ci", "p/bandit")

CAPA_BIN = shutil.which("capa") or "/Applications/capa"  # standalone release binary
FLOSS_BIN = shutil.which("floss") or "floss"
VT_KEYCHAIN_SERVICE = "virustotal-api-key"  # macOS Keychain item holding the VirusTotal API key
VT_API_KEY_ENV = "VT_API_KEY"               # fallback on systems without a Keychain (Linux, CI)


class ToolError(Exception):
    """An expected failure (bad path, unknown revision, ...) that the model should read as text."""


def _errors_as_text(tool):
    """Return a ToolError as "Error: ..." text, the convention read_file already uses."""
    @functools.wraps(tool)
    def wrapper(*args, **kwargs):
        try:
            return tool(*args, **kwargs)
        except ToolError as exc:
            return f"Error: {exc}"
    return wrapper


def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(int(value), high))


def _resolve(path: str) -> Path:
    """A path from the model; relative paths count from the project root."""
    candidate = Path(path)
    return candidate if candidate.is_absolute() else PROJECT_ROOT / candidate


def _display(path: Path) -> str:
    """The path as the model should pass it back to a tool (project-relative if possible)."""
    try:
        return path.relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return str(path)


def _is_within(path: Path, root: Path) -> bool:
    path, root = os.path.normpath(path), os.path.normpath(root)
    return path == root or path.startswith(root + os.sep)


def _regular_file(file_path: str) -> Path:
    """An existing file. Symlinks are refused: one inside a repository can point anywhere."""
    path = _resolve(file_path)
    if path.is_symlink():
        raise ToolError(f"{file_path} is a symlink to {os.readlink(path)}; not following it")
    if not path.is_file():
        raise ToolError(f"not a file: {file_path}" if path.exists() else f"file not found: {file_path}")
    return path


def _clip(text: str, limit: int = MAX_OUTPUT_CHARS) -> str:
    if len(text) <= limit:
        return text
    return f"{text[:limit]}\n... [truncated: {len(text) - limit} more characters]"


def _shorten(line: str, width: int = 200, focus: int = 0) -> str:
    """At most `width` characters of one line, around position `focus` (minified code is huge)."""
    if len(line) <= width:
        return line
    start = max(0, min(focus - width // 4, len(line) - width))
    end = start + width
    return f"{'...' if start else ''}{line[start:end]}{'...' if end < len(line) else ''}"


def _lines(text: str) -> list[str]:
    r"""The lines of a text, numbered the way git, Semgrep and the Python parser number them.

    str.splitlines() also breaks at \f, \x1c-\x1e, \x85, U+2028 and U+2029, so its line numbers
    drift from theirs, and a crafted file could change which code a finding appears to point at.
    """
    lines = [line.removesuffix("\r") for line in text.split("\n")]
    if lines and not lines[-1]:
        lines.pop()  # the newline that ends the last line
    return lines


def _from_timestamp(seconds, tz: str = "+0000") -> datetime | None:
    """A Unix time with a git-style UTC offset ("+0200") as a datetime; None if it is out of range."""
    try:
        offset = timedelta(hours=int(tz[1:3]), minutes=int(tz[3:5])) * (-1 if tz.startswith("-") else 1)
        return datetime.fromtimestamp(int(seconds), timezone(offset))
    except (ValueError, TypeError, OverflowError, OSError):
        return None


def _text_files(root: Path, file_glob: str | None = None):
    """Yield (path, text) for every text file under `root`, or for `root` itself if it is a file.

    Skips .git, symlinks (they can point outside the repository), binary files and files
    over MAX_TEXT_FILE_BYTES.
    """
    if root.is_file():
        paths = [root]
    else:
        paths = []
        for dirpath, dirnames, filenames in os.walk(root):  # does not enter symlinked directories
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
            paths += [Path(dirpath) / name for name in sorted(filenames)]
    for path in paths:
        relative = path.name if path == root else path.relative_to(root).as_posix()
        if file_glob and not (fnmatch.fnmatch(path.name, file_glob) or fnmatch.fnmatch(relative, file_glob)):
            continue
        try:
            if path.is_symlink() or path.stat().st_size > MAX_TEXT_FILE_BYTES:
                continue
            data = path.read_bytes()
        except OSError:
            continue
        if b"\0" not in data[:8192]:
            yield path, data.decode("utf-8", errors="replace")


def _dotted_name(node: ast.AST) -> str | None:
    """Dotted name of a Name/Attribute chain such as os.path.join; None for calls, subscripts etc."""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if not isinstance(node, ast.Name):
        return None
    parts.append(node.id)
    return ".".join(reversed(parts))


def _run(command: list[str], name: str, timeout: int, **kwargs) -> subprocess.CompletedProcess:
    """Run an external program; a missing program or a timeout becomes a ToolError."""
    try:
        return subprocess.run(command, capture_output=True, timeout=timeout,
                              stdin=subprocess.DEVNULL, check=False, **kwargs)
    except FileNotFoundError:
        raise ToolError(f"{name} is not installed") from None
    except subprocess.TimeoutExpired:
        raise ToolError(f"{name} timed out after {timeout}s") from None


def _failure(proc: subprocess.CompletedProcess) -> str:
    """The most telling line a failed program printed."""
    text = (proc.stderr or proc.stdout or b"").decode("utf-8", errors="replace")
    lines = []
    for line in text.splitlines():
        line = re.sub(r"^(ERROR|CRITICAL)(:|\s+)[\w.]*:", "", line)   # "ERROR:name:" / "ERROR    name:"
        line = re.sub(r"\s{2,}[\w.-]+\.py:\d+\s*$", "", line).strip()  # rich logs end with "file.py:123"
        if line.strip("-=* ") and "WARNING" not in line:
            lines.append(line)
    errors = [line for line in lines if "error" in line.lower() or "fatal" in line.lower()]
    return (errors or lines or [f"exit code {proc.returncode}"])[0]


# Read-only git on untrusted repositories. A repository's own .git/config can name programs
# that git would run (fsmonitor, hooks, gpg to show signatures, external diff, textconv).
# These options, --no-ext-diff/--no-textconv on the commands and a clean environment switch
# them off; protocol.allow=never keeps git off the network.
_GIT_OPTIONS = (
    "--no-pager", "--literal-pathspecs",
    "-c", "core.fsmonitor=false",
    "-c", "core.hooksPath=/dev/null",
    "-c", "log.showSignature=false",
    "-c", "protocol.allow=never",
    "-c", "core.quotePath=false",
    "-c", "color.ui=never",
)


def _git(repo: Path, *args: str) -> str:
    """Run a read-only git command in `repo` and return its output."""
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": os.environ.get("HOME", ""),
        "LC_ALL": "C",                  # English messages for the model
        "GIT_CONFIG_NOSYSTEM": "1",     # ignore the system and user git config
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_NO_LAZY_FETCH": "1",
    }
    command = ["git", *_GIT_OPTIONS, f"--git-dir={repo / '.git'}", f"--work-tree={repo}", *args]
    proc = _run(command, "git", timeout=120, env=env)
    if proc.returncode != 0:
        raise ToolError(f"git {args[0]}: {_failure(proc)}")
    return proc.stdout.decode("utf-8", errors="replace")


def _git_repo(repo_path: str) -> Path:
    repo = _resolve(repo_path)
    if not (repo / ".git").is_dir():
        raise ToolError(f"not the root of a git repository: {repo_path}")
    return repo


def _commit(repo: Path, revision: str) -> str:
    """Full hash of the commit a revision names (hash, tag, branch, HEAD~2, ...)."""
    if not revision or revision.startswith("-"):  # a "revision" must never become a git option
        raise ToolError(f"invalid revision: {revision!r}")
    try:
        return _git(repo, "rev-parse", "--verify", "--quiet", "--end-of-options",
                    f"{revision}^{{commit}}").strip()
    except ToolError:
        raise ToolError(f"unknown revision {revision!r} in {_display(repo)}") from None


def _repo_relpath(repo: Path, path: str) -> str:
    """`path` relative to the repository root. Accepts "src/x.py" as well as the
    project-relative form the other tools print ("target_repos/<repo>/src/x.py")."""
    candidate = Path(path)
    if not candidate.is_absolute():
        from_project = PROJECT_ROOT / candidate
        candidate = from_project if _is_within(from_project, repo) else repo / candidate
    if not _is_within(candidate, repo):
        raise ToolError(f"{path} is outside the repository {_display(repo)}")
    return Path(os.path.relpath(os.path.normpath(candidate), os.path.normpath(repo))).as_posix()


@_errors_as_text
def search_code(path: str, pattern: str, regex: bool = False, file_glob: str | None = None,
                max_results: int = 50) -> dict | str:
    r"""Search the current files of a repository for text, ignoring case.

    Only the checked-out files are searched; for code that was deleted earlier, use
    git_log with diff_pattern.

    Args:
        path: Repository, sub-directory or single file, e.g. "target_repos/<repo>".
        pattern: Text to find, e.g. "def main" or "TODO".
        regex: Treat pattern as a Python regular expression, e.g. "import\s+\w+".
        file_glob: Only files whose name or path matches, e.g. "*.py" or ".github/*".
        max_results: Maximum number of matching lines to return (1-100).

    Returns:
        {"total_matches": n, "matches": ["path:line: code", ...]}; each path can be passed
        to read_file as it is.
    """
    root = _resolve(path)
    if not root.exists():
        raise ToolError(f"not found: {path}")
    if not pattern:
        raise ToolError("pattern is empty")
    try:
        matcher = re.compile(pattern if regex else re.escape(pattern), re.IGNORECASE)
    except re.error as exc:
        raise ToolError(f"invalid regular expression {pattern!r}: {exc}") from None
    limit = _clamp(max_results, 1, 100)
    matches, total, searched = [], 0, 0
    for file, text in _text_files(root, file_glob):
        searched += 1
        for lineno, line in enumerate(_lines(text), start=1):
            if hit := matcher.search(line):
                total += 1
                if len(matches) < limit:
                    matches.append(f"{_display(file)}:{lineno}: {_shorten(line, focus=hit.start()).strip()}")
    return {"pattern": pattern, "files_searched": searched, "total_matches": total, "matches": matches}


@_errors_as_text
def git_log(repo_path: str, max_count: int = 20, path: str | None = None,
            author: str | None = None, diff_pattern: str | None = None) -> dict | str:
    """Commit history of a repository: who changed what, and when.

    Always lists every contributor with their number of commits and first and last commit
    date, then the newest commits with author, date, subject and changed files. The
    filters can be combined.

    Args:
        repo_path: The repository, e.g. "target_repos/<repo>".
        max_count: How many commits to list, newest first (1-100).
        path: Only commits that changed this file or directory.
        author: Only commits whose author name or e-mail contains this text.
        diff_pattern: Only commits that added or removed a line matching this POSIX regular
            expression (case-insensitive), e.g. "subprocess|socket". This also finds code
            that was committed and deleted again.
    """
    repo = _git_repo(repo_path)
    # Names, e-mails and subjects may hold any character but a newline (a crafted commit can
    # contain the separators a format string would rely on), so every field gets its own line.
    contributors: dict[str, dict] = {}
    for line in _lines(_git(repo, "log", "--format=%aI %an <%ae>", "HEAD")):
        when, _, who = line.partition(" ")
        day = when[:10]
        entry = contributors.setdefault(who, {"author": who, "commits": 0, "first": day, "last": day})
        entry["commits"] += 1
        entry["first"], entry["last"] = min(entry["first"], day), max(entry["last"], day)

    filters = [f"--author={author}"] if author else []
    if diff_pattern:
        filters.append(f"-G{diff_pattern}")
    paths = ["--", _repo_relpath(repo, path)] if path else []
    options = ["--regexp-ignore-case", "--no-ext-diff", "--no-textconv", *filters, "HEAD", *paths]
    marker = f"commit-{secrets.token_hex(8)}"  # unguessable, so no commit message can fake a record
    out = _git(repo, "log", f"--max-count={_clamp(max_count, 1, 100)}", "--name-status",
               f"--format={marker}%n%h%n%an <%ae>%n%aI%n%cn <%ce>%n%cI%n%s", *options)
    commits = []
    for record in out.split(f"{marker}\n")[1:]:
        fields = _lines(record)
        if len(fields) < 6:
            continue
        sha, who, date, committer, committed, subject = fields[:6]
        commit = {"commit": sha, "date": date, "author": who}
        if committer != who:
            commit["committer"] = committer
        if committed != date:
            commit["committed"] = committed
        files = [" ".join(change.split("\t")) for change in fields[6:] if change.strip()]
        commit["subject"] = subject
        commit["files"] = files[:15] + ([f"... and {len(files) - 15} more"] if len(files) > 15 else [])
        commits.append(commit)

    summary = list(contributors.values())
    result = {
        "repository": _display(repo),
        "total_commits": sum(c["commits"] for c in summary),
        "first_commit": min(c["first"] for c in summary),
        "last_commit": max(c["last"] for c in summary),
        "contributors": sorted(summary, key=lambda c: c["first"]),
    }
    if filters or paths:
        result["matching_commits"] = len(_git(repo, "log", "--format=%h", *options).splitlines())
    result["commits"] = commits
    return result


def _days(earlier: str | None, later: str | None) -> int | None:
    if not earlier or not later:
        return None
    return (datetime.fromisoformat(later) - datetime.fromisoformat(earlier)).days


@_errors_as_text
def get_repo_meta(repo_path: str) -> dict | str:
    """Platform metadata of a repository, as its hosting service reports it.

    Creation date, stars, forks, downloads, issues, maintainers (when each was added and
    how old their accounts are), releases (signed or not), branch protection and security
    policy. The repository's author cannot forge this view, so weigh it separately from
    the repository's content.

    Args:
        repo_path: Repository path or name, e.g. "target_repos/<repo>" or "<repo>".

    Returns:
        The metadata plus "derived": ages in days, counted up to "fetched_at".
    """
    name = Path(repo_path.rstrip("/")).name
    file = META_DIR / f"{name}.json"
    if not name or not file.is_file():
        known = ", ".join(sorted(p.stem for p in META_DIR.glob("*.json")))
        raise ToolError(f"no metadata for {repo_path!r}; known repositories: {known}")
    meta = json.loads(file.read_text(encoding="utf-8"))
    fetched = meta.get("fetched_at")
    releases = [r["date"] for r in meta.get("releases", []) if r.get("date")]
    meta["derived"] = {
        "repo_age_days": _days(meta.get("created_at"), fetched),
        "days_since_last_release": (_days(max(releases, key=datetime.fromisoformat), fetched)
                                    if releases else None),
        "maintainers": [
            {"handle": m.get("handle"),
             "maintainer_for_days": _days(m.get("added_at"), fetched),
             "account_age_when_added_days": _days(m.get("account_created_at"), m.get("added_at"))}
            for m in meta.get("maintainers", [])
        ],
    }
    return meta


@_errors_as_text
def run_semgrep(repo_path: str, ruleset: str = "p/default", max_results: int = 50) -> dict | str:
    """Static analysis with Semgrep rules; the code is parsed, never run.

    Every file is scanned, including tests and files the repository asks scanners to skip.
    The ruleset is downloaded from the Semgrep registry; metrics are off, so nothing about
    the scanned code is sent.

    Args:
        repo_path: The repository or a sub-directory, e.g. "target_repos/<repo>".
        ruleset: "p/default" (broad security rules, the best first choice), "p/python",
            "p/security-audit" (more and noisier), "p/secrets", "p/github-actions" (CI
            workflows), "p/ci" or "p/bandit".
        max_results: Maximum number of findings to return (1-100), most severe first.

    Returns:
        {"total_findings": n, "findings": [{"rule", "severity", "location", "code",
        "message", "cwe"}, ...]}.
    """
    if ruleset not in SEMGREP_RULESETS:
        raise ToolError(f"unknown ruleset {ruleset!r}; choose one of {', '.join(SEMGREP_RULESETS)}")
    target = _resolve(repo_path)
    if not target.is_dir():
        raise ToolError(f"directory not found: {repo_path}")
    proc = _run([
        "semgrep", "scan", "--config", ruleset, "--json", "--quiet",
        "--metrics=off", "--disable-version-check",
        "--no-git-ignore",                 # also scan untracked and git-ignored files
        "--x-ignore-semgrepignore-files",  # experimental flag: a repo's .semgrepignore must not hide files
        "--exclude=.git", "--timeout=30", f"--max-target-bytes={MAX_TEXT_FILE_BYTES}", ".",
    ], "semgrep", timeout=900, cwd=target)
    try:
        report = json.loads(proc.stdout)
    except json.JSONDecodeError:
        raise ToolError(f"semgrep failed: {_failure(proc)}") from None

    severity = {"ERROR": 0, "WARNING": 1, "INFO": 2}
    results = sorted(report.get("results", []), key=lambda r: (
        severity.get(r["extra"].get("severity"), 3), r["path"], r["start"]["line"]))
    sources: dict[Path, list[str]] = {}
    findings = []
    for r in results[:_clamp(max_results, 1, 100)]:
        file = target / r["path"]
        if file not in sources:  # without a Semgrep login the JSON leaves out the code itself
            readable = file.is_file() and not file.is_symlink()
            sources[file] = _lines(file.read_text(encoding="utf-8", errors="replace")) if readable else []
        lines, lineno = sources[file], r["start"]["line"]
        rule = r["check_id"].split(".")
        if len(rule) > 1 and rule[-1] == rule[-2]:
            rule.pop()  # registry rule ids repeat their last part
        finding = {
            "rule": ".".join(rule),
            "severity": r["extra"].get("severity"),
            "location": f"{_display(file)}:{lineno}",
            "code": _shorten(lines[lineno - 1]).strip() if 0 < lineno <= len(lines) else "",
            "message": _shorten(" ".join(r["extra"].get("message", "").split()), 300),
        }
        cwe = (r["extra"].get("metadata") or {}).get("cwe")
        if cwe:
            finding["cwe"] = str(cwe[0] if isinstance(cwe, list) else cwe).split(":")[0]
        findings.append(finding)

    result = {"ruleset": ruleset, "files_scanned": len(report.get("paths", {}).get("scanned", [])),
              "total_findings": len(results), "findings": findings}
    if report.get("errors"):
        result["scan_errors"] = [_shorten(" ".join(str(e.get("message", e)).split()), 200)
                                 for e in report["errors"][:5]]
    if (target / ".semgrepignore").exists():
        result["note"] = "the repository ships a .semgrepignore; it was not honoured, so nothing was hidden"
    return result


# --- check_dependencies -----------------------------------------------------

_PIP_OPTION_RISKS = {
    "-i": "replaces the package index",
    "--index-url": "replaces the package index",
    "--extra-index-url": "adds a second package index (dependency confusion risk)",
    "-f": "installs from an extra location",
    "--find-links": "installs from an extra location",
    "--trusted-host": "turns off TLS certificate checks for that host",
    "-e": "installs an editable or VCS checkout",
    "--editable": "installs an editable or VCS checkout",
}
_SETUP_KEYWORDS = {"install_requires": "runtime", "setup_requires": "build", "tests_require": "test"}


def _requirement_list(value) -> list[str] | None:
    """An install_requires-style value (list or multi-line string) as a list; None if unusable."""
    if isinstance(value, str):
        value = value.splitlines()
    if not isinstance(value, (list, tuple)):
        return None
    return [item.strip() for item in value if isinstance(item, str) and item.strip()]


def _literal(node: ast.AST, constants: dict[str, ast.AST]):
    """The value of a literal, following one module-level `NAME = literal`; None if computed."""
    if isinstance(node, ast.Name):
        node = constants.get(node.id, node)
    try:
        return ast.literal_eval(node)
    except (ValueError, TypeError, SyntaxError, RecursionError):
        return None


def _deps_requirements_txt(text: str, source: str, deps: list, hooks: list, notes: list) -> None:
    for line in text.replace("\\\n", " ").splitlines():
        line = re.sub(r"(^|\s)#.*", "", line).strip()
        if not line:
            continue
        if line.startswith("-"):
            option = re.split(r"[\s=]", line, maxsplit=1)[0]
            if option in _PIP_OPTION_RISKS:
                notes.append(f"{source}: '{line}' {_PIP_OPTION_RISKS[option]}")
            continue  # -r/-c name other files; those are read on their own
        deps.append((re.sub(r"\s--hash[=\s]\S+", "", line), "runtime", source))


def _deps_setup_py(text: str, source: str, deps: list, hooks: list, notes: list) -> None:
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):
        notes.append(f"{source}: not valid Python, dependencies unknown")
        return
    constants = {target.id: node.value for node in tree.body if isinstance(node, ast.Assign)
                 for target in node.targets if isinstance(target, ast.Name)}
    calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)
             and (_dotted_name(node.func) or "").rsplit(".", 1)[-1] == "setup"]
    if not calls:
        notes.append(f"{source}: no setup() call found")
    for call in calls:
        for keyword in call.keywords:
            value = keyword.value
            if keyword.arg in _SETUP_KEYWORDS:
                requirements = _requirement_list(_literal(value, constants))
                if requirements is None:
                    notes.append(f"{source}: {keyword.arg} is computed when setup.py runs "
                                 f"({_shorten(ast.unparse(value), 80)})")
                    continue
                deps.extend((r, _SETUP_KEYWORDS[keyword.arg], source) for r in requirements)
            elif keyword.arg == "extras_require":
                extras = _literal(value, constants)
                if not isinstance(extras, dict):
                    notes.append(f"{source}: extras_require is computed when setup.py runs")
                    continue
                for extra, requirements in extras.items():
                    deps.extend((r, f"extra:{extra}", source) for r in _requirement_list(requirements) or [])
            elif keyword.arg == "dependency_links":
                for url in _requirement_list(_literal(value, constants)) or []:
                    notes.append(f"{source}: dependency_links {url} installs from outside the package index")
            elif keyword.arg == "cmdclass":
                commands = constants.get(value.id, value) if isinstance(value, ast.Name) else value
                if isinstance(commands, ast.Dict):
                    for key, cls in zip(commands.keys, commands.values):
                        command = key.value if isinstance(key, ast.Constant) else "?"
                        hooks.append(f"{source}: replaces the '{command}' command with "
                                     f"{ast.unparse(cls)}; that code runs during pip install/build")
                else:
                    hooks.append(f"{source}: cmdclass={_shorten(ast.unparse(value), 80)} adds custom "
                                 "commands that run during pip install/build")


def _deps_setup_cfg(text: str, source: str, deps: list, hooks: list, notes: list) -> None:
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read_string(text)
    except configparser.Error:
        notes.append(f"{source}: unreadable, dependencies unknown")
        return
    for key, kind in _SETUP_KEYWORDS.items():
        deps.extend((r, kind, source) for r in _requirement_list(parser.get("options", key, fallback="")) or [])
    if parser.has_section("options.extras_require"):
        for extra, value in parser.items("options.extras_require"):
            deps.extend((r, f"extra:{extra}", source) for r in _requirement_list(value) or [])
    if parser.has_option("options", "cmdclass"):
        hooks.append(f"{source}: cmdclass {' '.join(parser.get('options', 'cmdclass').split())} "
                     "adds custom commands that run during pip install/build")


def _deps_pyproject(text: str, source: str, deps: list, hooks: list, notes: list) -> None:
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        notes.append(f"{source}: not valid TOML, dependencies unknown")
        return
    def array(value) -> list[str]:  # pyproject.toml only allows arrays of requirement strings here
        return _requirement_list(value) if isinstance(value, list) else []

    project = data.get("project", {})
    deps.extend((r, "runtime", source) for r in array(project.get("dependencies")))
    for extra, requirements in (project.get("optional-dependencies") or {}).items():
        deps.extend((r, f"extra:{extra}", source) for r in array(requirements))
    build = data.get("build-system", {})
    deps.extend((r, "build", source) for r in array(build.get("requires")))
    if build.get("backend-path"):
        hooks.append(f"{source}: the build backend {build.get('build-backend')!r} is loaded from the "
                     f"repository itself ({build['backend-path']}); its code runs on every build and install")
    if "dependencies" in data.get("tool", {}).get("poetry", {}):
        notes.append(f"{source}: Poetry dependencies ([tool.poetry.dependencies]) are not evaluated")


def _dependency_files(repo: Path) -> list[Path]:
    """setup.py, setup.cfg, pyproject.toml and requirements files anywhere in the repository."""
    files = []
    for dirpath, dirnames, filenames in os.walk(repo):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            requirements = name.endswith(".txt") and ("requirements" in name or Path(dirpath).name == "requirements")
            file = Path(dirpath) / name
            if (requirements or name in ("setup.py", "setup.cfg", "pyproject.toml")) and not file.is_symlink():
                files.append(file)
    return files


def _version_candidates(*specifier_sets: SpecifierSet) -> list[Version]:
    """Versions at, just below and just above every bound in the given specifier sets.

    Two version ranges overlap exactly when one of these candidates lies in both
    (pre-release and epoch corner cases aside).
    """
    candidates = [Version("0")]
    for specifiers in specifier_sets:
        for spec in specifiers:
            try:
                bound = Version(spec.version.removesuffix(".*"))
            except InvalidVersion:
                continue
            release = bound.release
            candidates += [bound, Version(".".join(map(str, (*release, 0, 1))))]
            nonzero = [i for i, part in enumerate(release) if part]
            if nonzero:
                i = nonzero[-1]
                candidates.append(Version(".".join(map(str, (*release[:i], release[i] - 1, 999999)))))
    return candidates


def _vulnerability_status(declared: SpecifierSet, affected: SpecifierSet) -> str | None:
    """How a declared version constraint relates to an advisory's affected versions."""
    if not len(declared):
        return "unpinned"
    pins = [s for s in declared if s.operator in ("==", "===") and "*" not in s.version]
    if pins:
        try:
            pinned = Version(pins[0].version)
        except InvalidVersion:
            return None
        return "vulnerable" if affected.contains(pinned, prereleases=True) else None
    if any(declared.contains(v, prereleases=True) and affected.contains(v, prereleases=True)
           for v in _version_candidates(declared, affected)):
        return "allows_vulnerable"
    return None


@_errors_as_text
def check_dependencies(repo_path: str) -> dict | str:
    """Dependencies a repository declares, checked against the local vulnerability list.

    Reads requirements*.txt, setup.py, setup.cfg and pyproject.toml statically: nothing is
    installed, imported or run. Each listed vulnerability has a status: "vulnerable" (the
    pinned version is affected), "allows_vulnerable" (the allowed version range includes
    affected versions) or "unpinned" (no version constraint at all). Also reports code that
    runs when the package is installed or built, and packages fetched from outside the
    package index.

    Args:
        repo_path: The repository, e.g. "target_repos/<repo>".
    """
    repo = _resolve(repo_path)
    if not repo.is_dir():
        raise ToolError(f"directory not found: {repo_path}")
    parsers = {"setup.py": _deps_setup_py, "setup.cfg": _deps_setup_cfg, "pyproject.toml": _deps_pyproject}
    found, hooks, notes, files = [], [], [], []
    for file in _dependency_files(repo):
        source = file.relative_to(repo).as_posix()
        files.append(source)
        parse = parsers.get(file.name, _deps_requirements_txt)
        try:
            parse(file.read_text(encoding="utf-8", errors="replace"), source, found, hooks, notes)
        except (AttributeError, TypeError, ValueError, RecursionError):  # odd structure, absurd nesting
            notes.append(f"{source}: unexpected structure, skipped")

    declared: dict[str, dict] = {}  # requirement text -> {"req", "kinds", "sources"}
    for text, kind, source in found:
        try:
            req = Requirement(text)
        except InvalidRequirement:
            reason = ("installs straight from a URL, bypassing the package index" if "://" in text
                      else "is not a valid requirement")
            notes.append(f"{source}: {text!r} {reason}")
            continue
        if req.url:
            notes.append(f"{source}: {req.name} comes straight from {req.url}, bypassing the package index")
        entry = declared.setdefault(str(req), {"req": req, "kinds": [], "sources": []})
        for key, value in (("kinds", kind), ("sources", source)):
            if value not in entry[key]:
                entry[key].append(value)

    vulndb = json.loads(VULNDB_PATH.read_text(encoding="utf-8"))
    advisories: dict[str, list[dict]] = {}
    for advisory in vulndb.get("vulnerabilities", []):
        advisories.setdefault(canonicalize_name(advisory["package"]), []).append(advisory)
    vulnerabilities = []
    for text, entry in declared.items():
        for advisory in advisories.get(canonicalize_name(entry["req"].name), []):
            try:
                status = _vulnerability_status(entry["req"].specifier, SpecifierSet(advisory["affected"]))
            except InvalidSpecifier:
                continue
            if status:
                vulnerabilities.append({
                    "dependency": text, "status": status, "id": advisory.get("id"),
                    "affected": advisory["affected"], "fixed_in": advisory.get("fixed_in"),
                    "summary": advisory.get("summary"), "declared_in": ", ".join(entry["sources"]),
                })

    return {
        "repository": _display(repo),
        "files_read": files,
        "dependencies": [f"{text} [{', '.join(e['kinds'])}] ({', '.join(e['sources'])})"
                         for text, e in declared.items()],
        "vulnerabilities": vulnerabilities,
        "install_time_code": hooks,
        "notes": notes if files else ["no dependency declarations found"],
        "vulnerability_db": f"{_display(VULNDB_PATH)}, updated {vulndb.get('updated_at', 'unknown')}",
    }


@_errors_as_text
def git_blame(repo_path: str, file_path: str, start_line: int = 1, end_line: int | None = None,
              revision: str = "HEAD") -> str:
    """Show who last changed each line of a file, in which commit and when.

    Args:
        repo_path: The repository, e.g. "target_repos/<repo>".
        file_path: The file, relative to the repository ("src/pkg/module.py") or as other
            tools print it ("target_repos/<repo>/src/pkg/module.py").
        start_line: First line to show (1-based).
        end_line: Last line to show (inclusive); without it, up to 300 lines are shown.
        revision: Commit whose version of the file is examined (default HEAD).

    Returns:
        The authors of the range, then one row per line: commit, date, author, line number
        and code.
    """
    repo = _git_repo(repo_path)
    relative = _repo_relpath(repo, file_path)
    commit = _commit(repo, revision)
    first = max(1, int(start_line))
    last = int(end_line) if end_line is not None else first + 299
    if last < first:
        raise ToolError("end_line is before start_line")
    out = _git(repo, "blame", "--line-porcelain", "--no-textconv", "-L", f"{first},{last}",
               commit, "--", relative)
    rows, authors, info = [], Counter(), {}
    for line in _lines(out):  # split at "\n" only: source lines may contain \f or U+2028
        if line.startswith("\t"):  # the source line closes each record
            who = info.get("author", "?")
            authors[f"{who} {info.get('author-mail', '')}"] += 1
            when = _from_timestamp(info.get("author-time"), info.get("author-tz", "+0000"))
            day = when.date().isoformat() if when else "?"
            rows.append(f"{info.get('commit', '?')[:8]} {day:<10} {who[:18]:<18} {info.get('line', '?'):>5}| "
                        f"{_shorten(line[1:], 300)}")
        else:
            key, _, value = line.partition(" ")
            if re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", key):
                info = {"commit": key, "line": value.split()[1]}
            else:
                info[key] = value
    header = (f"git blame {_display(repo)}/{relative} at {commit[:8]}, "
              f"lines {first}-{first + len(rows) - 1}\nAuthors: "
              + ", ".join(f"{who} ({n} line{'s' if n != 1 else ''})" for who, n in authors.most_common()))
    return _clip(header + "\n" + "\n".join(rows))


@_errors_as_text
def git_diff(repo_path: str, commit: str = "HEAD", base: str | None = None,
             path: str | None = None) -> str:
    """Show the changes made by one commit, or between two versions of a repository.

    Args:
        repo_path: The repository, e.g. "target_repos/<repo>".
        commit: Commit to inspect: a hash, tag, branch or e.g. "HEAD~3" (default HEAD).
        base: Optional older version to compare with. Without it, the diff shows what
            `commit` itself changed compared with its parent.
        path: Optional file or directory to limit the diff to.

    Returns:
        For a single commit its author, date and message; then a per-file summary of
        changed lines and the patch.
    """
    repo = _git_repo(repo_path)
    target = _commit(repo, commit)
    if base:
        old = _commit(repo, base)
        header = f"diff {old[:8]}..{target[:8]}\n"
    else:
        try:
            old = _commit(repo, f"{target}^")
        except ToolError:  # the first commit has no parent: compare it with an empty tree
            old = _git(repo, "hash-object", "-t", "tree", os.devnull).strip()
        header = _git(repo, "show", "--no-patch",
                      "--format=commit %H%nAuthor: %an <%ae>%nDate:   %aI%n%n%B", target)
    paths = ["--", _repo_relpath(repo, path)] if path else []
    patch = _git(repo, "diff", "--no-ext-diff", "--no-textconv", "--find-renames", "--stat=100",
                 "--patch", old, target, *paths)
    body = "\n".join(_shorten(line, 400) for line in _lines(patch)) or "(no changes)"
    return _clip(f"{header.rstrip()}\n\n{body}")


_REFERENCE_KINDS = ("definition", "import", "assignment", "parameter", "call", "use", "string", "text")


def _python_references(tree: ast.AST, symbol: str) -> list[tuple[int, str]]:
    """(line, kind) for every place a parsed module defines, imports or uses `symbol`."""
    dotted = "." in symbol
    called = {id(node.func) for node in ast.walk(tree) if isinstance(node, ast.Call)}

    def same(name: str | None) -> bool:
        return name is not None and (name == symbol or name.endswith("." + symbol))

    hits = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            hit, kind = node.name == symbol, "definition"
        elif isinstance(node, ast.Import):
            hit, kind = any(same(a.name) or a.asname == symbol for a in node.names), "import"
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            hit = same(module) or any(same(f"{module}.{a.name}") or a.asname == symbol for a in node.names)
            kind = "import"
        elif isinstance(node, ast.arg):
            hit, kind = node.arg == symbol, "parameter"
        elif isinstance(node, (ast.Name, ast.Attribute)):
            if isinstance(node, ast.Name):
                hit = not dotted and node.id == symbol
            else:
                hit = same(_dotted_name(node)) if dotted else node.attr == symbol
            kind = ("assignment" if isinstance(node.ctx, ast.Store)
                    else "call" if id(node) in called else "use")
        elif isinstance(node, ast.Constant):
            hit, kind = node.value == symbol, "string"
        else:
            continue
        if hit:
            hits.append((node.lineno, kind))
    return hits


@_errors_as_text
def find_references(path: str, symbol: str, max_results: int = 50) -> dict | str:
    """Find where a function, class, variable or attribute is defined, imported and used.

    Python files are parsed, so comments don't match, but a string equal to the name
    does (getattr(obj, "name") reaches it too). Other text files, and Python files that
    don't parse, are searched for the whole word. For arbitrary text use search_code.

    Args:
        path: Repository, sub-directory or single file, e.g. "target_repos/<repo>".
        symbol: A name such as "main" or "Config", or a dotted name such as "os.path.join"
            to find that attribute access.
        max_results: Maximum number of hits to return (1-100).

    Returns:
        {"total": n, "hits": ["path:line [kind] code", ...]} with definitions and imports
        first; kind is definition, import, assignment, parameter, call, use, string or text.
    """
    if not re.fullmatch(r"[A-Za-z_]\w*(\.[A-Za-z_]\w*)*", symbol):
        raise ToolError(f"not a Python name: {symbol!r}; use search_code for other text")
    root = _resolve(path)
    if not root.exists():
        raise ToolError(f"not found: {path}")
    word = re.compile(rf"\b{re.escape(symbol)}\b")
    hits = []
    for file, text in _text_files(root):
        lines = _lines(text)  # numbered like the parser's line numbers
        found = None
        if file.suffix in (".py", ".pyi", ".pyw"):
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")  # e.g. SyntaxWarning for invalid escapes
                    found = _python_references(ast.parse(text), symbol)
            except (SyntaxError, ValueError, RecursionError):
                pass  # not valid Python 3, or built to break parsers: fall back to text search
        if found is None:
            found = [(lineno, "text") for lineno, line in enumerate(lines, start=1) if word.search(line)]
        for lineno, kind in sorted(set(found)):
            code = lines[lineno - 1] if lineno <= len(lines) else ""
            hits.append((_REFERENCE_KINDS.index(kind), _display(file), lineno, kind, _shorten(code).strip()))
    hits.sort()
    return {"symbol": symbol, "total": len(hits),
            "hits": [f"{file}:{lineno} [{kind}] {code}"
                     for _, file, lineno, kind, code in hits[:_clamp(max_results, 1, 100)]]}


@_errors_as_text
def get_file_hash(file_path: str) -> dict | str:
    """MD5, SHA-1 and SHA-256 of a file, e.g. to look it up with check_virustotal.

    Args:
        file_path: The file, e.g. "target_repos/<repo>/lib/module.so".
    """
    path = _regular_file(file_path)
    digests = {name: hashlib.new(name, usedforsecurity=False) for name in ("md5", "sha1", "sha256")}
    with path.open("rb") as fh:
        while chunk := fh.read(1024 * 1024):
            for digest in digests.values():
                digest.update(chunk)
    return {"file": _display(path), "size_bytes": path.stat().st_size,
            **{name: digest.hexdigest() for name, digest in digests.items()}}


_SIGNATURES = (  # (offset, magic bytes, kind, description)
    (0, b"\x7fELF", "elf", "ELF executable or shared library (Linux)"),
    (0, b"\xcf\xfa\xed\xfe", "macho", "Mach-O executable or library (macOS)"),
    (0, b"\xce\xfa\xed\xfe", "macho", "Mach-O executable or library (macOS)"),
    (0, b"\xca\xfe\xba\xbe", "macho", "Mach-O universal binary (or Java class file)"),
    (0, b"MZ", "pe", "Windows executable or DLL (PE)"),
    (0, b"\x00asm", "wasm", "WebAssembly module"),
    (0, b"PK\x03\x04", "zip", "ZIP archive (also wheel, egg, jar)"),
    (0, b"\x1f\x8b", "gzip", "gzip-compressed data"),
    (0, b"BZh", "bzip2", "bzip2-compressed data"),
    (0, b"\xfd7zXZ\x00", "xz", "xz-compressed data"),
    (0, b"7z\xbc\xaf\x27\x1c", "7z", "7-Zip archive"),
    (257, b"ustar", "tar", "tar archive"),
    (0, b"%PDF-", "pdf", "PDF document"),
    (0, b"\x89PNG\r\n\x1a\n", "png", "PNG image"),
    (0, b"\xff\xd8\xff", "jpeg", "JPEG image"),
    (0, b"GIF8", "gif", "GIF image"),
    (0, b"SQLite format 3\x00", "sqlite", "SQLite database"),
)
_TEXT_SUFFIXES = (".py", ".pyi", ".txt", ".md", ".rst", ".cfg", ".ini", ".toml", ".json",
                  ".yml", ".yaml", ".sh", ".js", ".ts", ".html", ".css", ".csv", ".xml")
_EXPECTED_KINDS = {
    ".so": {"elf", "macho"}, ".dylib": {"macho"}, ".dll": {"pe"}, ".exe": {"pe"}, ".pyd": {"pe"},
    ".whl": {"zip"}, ".zip": {"zip"}, ".egg": {"zip"}, ".jar": {"zip"},
    ".gz": {"gzip"}, ".tgz": {"gzip"}, ".bz2": {"bzip2"}, ".xz": {"xz"}, ".tar": {"tar"},
    ".pdf": {"pdf"}, ".png": {"png"}, ".jpg": {"jpeg"}, ".jpeg": {"jpeg"}, ".gif": {"gif"},
    ".pyc": {"pyc"}, ".wasm": {"wasm"}, ".db": {"sqlite"}, ".sqlite": {"sqlite"},
    **{suffix: {"text"} for suffix in _TEXT_SUFFIXES},
}


def _detect_type(head: bytes) -> tuple[str, str]:
    """(kind, description) of a file from its first bytes ("magic bytes")."""
    for offset, magic, kind, description in _SIGNATURES:
        if head[offset:offset + len(magic)] == magic:
            return kind, description
    if b"\0" in head:
        if head[2:4] == b"\r\n":
            return "pyc", "compiled Python bytecode (.pyc)"
        return "binary", "binary data of unknown format"
    if head.startswith(b"#!"):
        interpreter = head.split(b"\n", 1)[0].decode("utf-8", errors="replace")
        return "text", f"script ({interpreter[:80]})"
    return "text", "text"


def _entropy(data: bytes) -> float:
    """Shannon entropy in bits per byte (0 = constant, 8 = random)."""
    if not data:
        return 0.0
    total = len(data)
    return -sum(n / total * math.log2(n / total) for n in Counter(data).values())


@_errors_as_text
def get_file_metadata(file_path: str) -> dict | str:
    """Facts about one file: size, real type, entropy, line statistics and permissions.

    The type comes from the file's first bytes, not its name, and extension_matches_type
    says whether the two agree (an image name on an executable is a red flag). Entropy is
    in bits per byte: text and code about 4-5, base64 about 6, compressed, encrypted or
    packed data 7.5-8. A very long longest_line hints at minified or obfuscated code.
    Timestamps on disk only show when the file was checked out or unpacked; use git_log
    for its history.

    Args:
        file_path: The file, e.g. "target_repos/<repo>/lib/module.so".
    """
    path = _resolve(file_path)
    if path.is_symlink():
        return {"file": _display(path), "symlink_to": os.readlink(path),
                "note": "symbolic link; its target was not opened"}
    if not path.is_file():
        raise ToolError(f"not a file: {file_path}" if path.exists() else f"file not found: {file_path}")
    info = path.stat()
    with path.open("rb") as fh:
        sample = fh.read(4 * 1024 * 1024)  # type, entropy and line statistics use the first 4 MiB
    kind, description = _detect_type(sample[:4096])
    result = {"file": _display(path), "size_bytes": info.st_size, "type": description}
    expected = _EXPECTED_KINDS.get(path.suffix.lower())
    if expected:
        result["extension_matches_type"] = kind in expected
    result["entropy_bits_per_byte"] = round(_entropy(sample), 2)
    if kind == "text":
        lines = _lines(sample.decode("utf-8", errors="replace"))
        result["lines"] = len(lines)
        result["longest_line"] = max(map(len, lines), default=0)
    result["permissions"] = stat.filemode(info.st_mode)
    result["executable"] = bool(info.st_mode & 0o111)
    # an unpacked archive can carry any timestamp, including ones datetime cannot represent
    for key, seconds in (("modified", info.st_mtime), ("created", getattr(info, "st_birthtime", None))):
        if seconds is not None and (when := _from_timestamp(seconds)):
            result[key] = when.isoformat()
    return result


_vt_cache: dict[str, dict] = {}  # hash -> summary, so repeated lookups don't spend the API quota


def _vt_api_key() -> str | None:
    """The VirusTotal API key, fetched from the macOS Keychain only when a lookup needs it.

    That keeps it out of every file the agent's tools can read and out of os.environ, which
    every subprocess the tools start (semgrep, capa, ...) would inherit. VT_API_KEY is the
    fallback where there is no Keychain.
    """
    try:
        proc = _run(["security", "find-generic-password", "-s", VT_KEYCHAIN_SERVICE, "-w"],
                    "security", timeout=60)  # time to answer a Keychain unlock prompt
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.decode("utf-8").strip()
    except ToolError:  # no Keychain (not macOS), or nobody answered the unlock prompt
        pass
    return os.environ.get(VT_API_KEY_ENV) or None


def _vt_summary(file_hash: str, attributes: dict) -> dict:
    stats = attributes.get("last_analysis_stats", {})
    results = attributes.get("last_analysis_results", {})

    def day(key: str) -> str | None:
        stamp = attributes.get(key)
        return datetime.fromtimestamp(stamp, timezone.utc).date().isoformat() if stamp else None

    return {
        "hash": file_hash,
        "found": True,
        "malicious": stats.get("malicious", 0),
        "suspicious": stats.get("suspicious", 0),
        "undetected": stats.get("undetected", 0),
        "harmless": stats.get("harmless", 0),
        "threat_label": (attributes.get("popular_threat_classification") or {}).get("suggested_threat_label"),
        "detections": [f"{engine}: {r.get('result')}" for engine, r in sorted(results.items())
                       if r.get("category") in ("malicious", "suspicious")][:10],
        "type": attributes.get("type_description"),
        "names": (attributes.get("names") or [])[:5],
        "tags": (attributes.get("tags") or [])[:10],
        "reputation": attributes.get("reputation"),
        "first_seen": day("first_submission_date"),
        "last_analysed": day("last_analysis_date"),
        "link": f"https://www.virustotal.com/gui/file/{attributes.get('sha256', file_hash)}",
    }


@_errors_as_text
def check_virustotal(file_hash: str) -> dict | str:
    """Look a file hash up in VirusTotal and summarise what antivirus engines say about it.

    Only the hash is sent, never the file. "found": false means VirusTotal has never seen
    the file; that is common for new or self-built files and is no sign that it is safe.

    Args:
        file_hash: MD5, SHA-1 or SHA-256 hex digest, e.g. the sha256 from get_file_hash.
    """
    file_hash = file_hash.strip().lower()
    if not re.fullmatch(r"[0-9a-f]{32}|[0-9a-f]{40}|[0-9a-f]{64}", file_hash):
        raise ToolError("file_hash must be an MD5, SHA-1 or SHA-256 hex digest; get one with get_file_hash")
    if file_hash in _vt_cache:
        return _vt_cache[file_hash]
    api_key = _vt_api_key()
    if not api_key:
        raise ToolError("VirusTotal is not configured: no API key found")
    try:
        response = httpx.get(f"https://www.virustotal.com/api/v3/files/{file_hash}",
                             headers={"x-apikey": api_key, "accept": "application/json"}, timeout=30)
    except httpx.HTTPError as exc:
        raise ToolError(f"VirusTotal request failed: {exc}") from None
    if response.status_code == 404:
        result = {"hash": file_hash, "found": False}
    elif response.status_code in (401, 403):
        raise ToolError("VirusTotal rejected the API key")
    elif response.status_code == 429:
        raise ToolError("VirusTotal quota exceeded (free keys: 4 lookups per minute, 500 per day)")
    elif response.status_code != 200:
        raise ToolError(f"VirusTotal answered HTTP {response.status_code}")
    else:
        try:  # a proxy or captive portal can answer 200 with an HTML page
            attributes = response.json()["data"]["attributes"]
        except (ValueError, KeyError, TypeError):
            raise ToolError("VirusTotal sent an unreadable answer") from None
        result = _vt_summary(file_hash, attributes)
    _vt_cache[file_hash] = result
    return result


@_errors_as_text
def run_strings(file_path: str, min_length: int = 6, pattern: str | None = None,
                max_results: int = 100) -> dict | str:
    """Readable text inside a file, mainly a binary (like the Unix strings tool).

    Finds ASCII and UTF-16 strings (Windows programs store text as UTF-16). URLs and IP
    addresses among them are listed separately. Strings that a program assembles or
    decrypts only at run time are not visible here; run_floss finds those.

    Args:
        file_path: The file, e.g. "target_repos/<repo>/lib/module.so".
        min_length: Shortest string to report (4-100 characters).
        pattern: Optional case-insensitive regular expression; only matching strings are listed.
        max_results: Maximum number of strings to return (1-500).

    Returns:
        {"total_strings": n, "network_indicators": [...], "strings": ["0x1f40: text", ...]}.
    """
    path = _regular_file(file_path)
    try:
        matcher = re.compile(pattern, re.IGNORECASE) if pattern else None
    except re.error as exc:
        raise ToolError(f"invalid regular expression {pattern!r}: {exc}") from None
    with path.open("rb") as fh:
        data = fh.read(MAX_BINARY_BYTES)
    n = _clamp(min_length, 4, 100)
    found = [(m.start(), m.group().decode("ascii"))
             for m in re.finditer(rb"[\t\x20-\x7e]{%d,}" % n, data)]
    found += [(m.start(), m.group().decode("utf-16-le"))
              for m in re.finditer(rb"(?:[\t\x20-\x7e]\x00){%d,}" % n, data)]
    found.sort()
    indicator = re.compile(r"[a-z][a-z0-9+.-]*://[^\s\"'<>]+|\b(?:\d{1,3}\.){3}\d{1,3}\b", re.IGNORECASE)
    indicators = sorted({hit for _, text in found for hit in indicator.findall(text)})
    listed = [(offset, text) for offset, text in found if not matcher or matcher.search(text)]
    result = {"file": _display(path), "total_strings": len(found)}
    if pattern:
        result["matching_strings"] = len(listed)
    result["network_indicators"] = indicators[:50]
    result["strings"] = [f"0x{offset:x}: {_shorten(text, 200)}"
                         for offset, text in listed[:_clamp(max_results, 1, 500)]]
    if path.stat().st_size > MAX_BINARY_BYTES:
        result["note"] = f"only the first {MAX_BINARY_BYTES // (1024 * 1024)} MiB were read"
    return result


@_errors_as_text
def run_capa(file_path: str) -> dict | str:
    """What a binary is able to do, according to capa: e.g. "communicate via HTTP",
    "encrypt data using AES" or "persist via Run registry key", with MITRE ATT&CK techniques.

    For Windows PE and .NET files, ELF binaries and shellcode; not for scripts or source
    code. The binary is analysed statically, never run. Can take a few minutes.

    Args:
        file_path: The binary, e.g. "target_repos/<repo>/lib/module.so".
    """
    path = _regular_file(file_path)
    proc = _run([CAPA_BIN, "--json", "--quiet", "--", str(path)], "capa", timeout=900,
                env={**os.environ, "COLUMNS": "1000"})  # keeps capa's error messages on one line
    if proc.returncode != 0:
        raise ToolError(f"capa could not analyse {file_path}: {_failure(proc)}")
    try:
        report = json.loads(proc.stdout)
    except json.JSONDecodeError:
        raise ToolError("capa returned no readable result") from None
    analysis = report.get("meta", {}).get("analysis", {})
    capabilities, attack, mbc = [], set(), set()
    for name, rule in report.get("rules", {}).items():
        meta = rule.get("meta", {})
        if meta.get("lib"):
            continue  # building blocks that other rules use, not capabilities of their own
        capabilities.append(f"{name} ({meta.get('namespace')})")
        for t in meta.get("attack", []):
            technique = " / ".join(p for p in (t.get("technique"), t.get("subtechnique")) if p)
            attack.add(f"{t.get('tactic')}: {technique} [{t.get('id')}]")
        for b in meta.get("mbc", []):
            behavior = " / ".join(p for p in (b.get("behavior"), b.get("method")) if p)
            mbc.add(f"{b.get('objective')}: {behavior} [{b.get('id')}]")
    return {"file": _display(path), "format": analysis.get("format"), "arch": analysis.get("arch"),
            "os": analysis.get("os"), "capabilities": sorted(capabilities),
            "attack": sorted(attack), "mbc": sorted(mbc)}


@_errors_as_text
def run_floss(file_path: str, file_format: str = "auto", min_length: int = 6,
              max_results: int = 100) -> dict | str:
    """Strings a program hides from plain `strings` (FLOSS): stack strings built byte by
    byte, "tight" strings and strings decoded at run time by the program's own routines.

    For Windows PE files and raw shellcode. Plain strings are left out; run_strings lists
    those. FLOSS emulates the code; it is never run natively.

    Args:
        file_path: The binary, e.g. "target_repos/<repo>/bin/tool.exe".
        file_format: "auto" (PE files), or "sc32" / "sc64" for raw 32-/64-bit shellcode.
        min_length: Shortest string to report (4-100 characters).
        max_results: Maximum number of strings to return (1-500).
    """
    if file_format not in ("auto", "pe", "sc32", "sc64"):
        raise ToolError("file_format must be auto, pe, sc32 or sc64")
    path = _regular_file(file_path)
    proc = _run([FLOSS_BIN, "--json", "--quiet", "--no", "static", f"--format={file_format}",
                 f"--minimum-length={_clamp(min_length, 4, 100)}", "--", str(path)], "FLOSS", timeout=900)
    if proc.returncode != 0:
        raise ToolError(f"FLOSS could not analyse {file_path}: {_failure(proc)}")
    if not proc.stdout.strip():  # FLOSS prints nothing at all for a file without any plain strings
        return {"file": _display(path), "strings": [], "note": "no strings found"}
    try:
        report = json.loads(proc.stdout)
    except json.JSONDecodeError:
        raise ToolError("FLOSS returned no readable result") from None
    strings = report.get("strings", {})
    found = []
    for entry in strings.get("decoded_strings", []):
        found.append(f"[decoded by routine 0x{entry.get('decoding_routine', 0):x}] {_shorten(entry.get('string', ''))}")
    for kind in ("stack", "tight"):
        for entry in strings.get(f"{kind}_strings", []):
            found.append(f"[{kind} string in function 0x{entry.get('function', 0):x}] {_shorten(entry.get('string', ''))}")
    return {"file": _display(path), "language": report.get("metadata", {}).get("language") or None,
            "decoded": len(strings.get("decoded_strings", [])), "stack": len(strings.get("stack_strings", [])),
            "tight": len(strings.get("tight_strings", [])), "strings": found[:_clamp(max_results, 1, 500)]}


_YARA_MATCH = re.compile(r'^(?P<rule>\S+) \[(?P<tags>[^\]]*)\] \[(?P<meta>(?:[^"\]]|"(?:[^"\\]|\\.)*")*)\] (?P<file>.+)$')
_YARA_STRING = re.compile(r"^0x(?P<offset>[0-9a-f]+):(?P<id>\$\w*): (?P<data>.*)$")


@_errors_as_text
def run_yara(path: str, max_results: int = 50) -> dict | str:
    """Scan a file or directory with the configured YARA rules (signatures of known
    malware, hack tools and suspicious patterns).

    Args:
        path: File or directory, e.g. "target_repos/<repo>".
        max_results: Maximum number of matches to return (1-200).

    Returns:
        {"total_matches": n, "matches": [{"rule", "file", "tags", "description",
        "strings"}, ...]}; rule names are prefixed with the rule file they come from.
    """
    target = _resolve(path)
    if not target.exists():
        raise ToolError(f"not found: {path}")
    rule_files = sorted(p for p in YARA_RULES_DIR.rglob("*") if p.suffix in (".yar", ".yara"))
    if not rule_files:
        raise ToolError(f"no YARA rules in {_display(YARA_RULES_DIR)}; add .yar files there first")
    proc = _run(["yara", "--no-warnings", "--no-follow-symlinks", "--recursive", "--print-namespace",
                 "--print-tags", "--print-meta", "--print-strings", "--timeout=120",
                 *(f"{p.stem}:{p}" for p in rule_files), str(target)], "yara", timeout=900)
    if proc.returncode != 0:
        raise ToolError(f"yara failed: {_failure(proc)}")
    matches = []
    for line in _lines(proc.stdout.decode("utf-8", errors="replace")):  # file names may contain U+2028
        if m := _YARA_MATCH.match(line):
            description = re.search(r'(?:^|,)description="((?:[^"\\]|\\.)*)"', m["meta"])
            matches.append({"rule": m["rule"], "file": _display(Path(m["file"])),
                            "tags": m["tags"].split(",") if m["tags"] else [],
                            "description": description[1].replace('\\"', '"') if description else None,
                            "strings": []})
        elif (s := _YARA_STRING.match(line)) and matches and len(matches[-1]["strings"]) < 5:
            matches[-1]["strings"].append(f"0x{s['offset']} {s['id']}: {_shorten(s['data'], 100)}")
    return {"rules_files": len(rule_files), "total_matches": len(matches),
            "matches": matches[:_clamp(max_results, 1, 200)]}


# Agentic loop to process the response and execute functions based on the llm's output

message = result["choices"][0]["message"]

tool_call = message["tool_calls"][0]

function_name = tool_call["function"]["name"]
arguments = json.loads(tool_call["function"]["arguments"])

function = get_function_by_name(function_name)
if function:
    tool_result = function(**arguments)
    print(tool_result)
