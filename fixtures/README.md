# Fixture repositories

This directory was built by claude code and builds seven small, self-contained Git repositories with known
trust properties. Each fixture is a realistic little Python package — history, packaging,
tests and all — chosen so that a trust assessment has something concrete to
reason about.

## Layout

```
fixtures/
  generate_repos.py      the generator (standard library + the git CLI only)
  repo_specs/            one data module per repository, plus the shared model
  meta/<name>.json       platform metadata per repo (what a hosting API returns)
  vulndb.json            a small local vulnerability list for check_dependencies
  README.md              this file
target_repos/<name>/     the generated repositories (git-ignored, not committed)
```

The repositories are written to `target_repos/` and are **generated output**:
they are listed in `.gitignore` and must not be committed. Recreate them at any
time with:

```console
python fixtures/generate_repos.py
```

### Why metadata lives outside the repositories

`fixtures/meta/<name>.json` holds the facts a code-hosting API would report:
creation date, stars, maintainers and when they were added, releases, branch
protection and so on. This is kept **outside** the repositories on purpose — in
reality the author of a repository cannot forge the platform's view of it, so
the agent must be able to weigh repository contents and platform metadata
separately. Each metadata file is derived from the same spec that builds the
repository, so the two can never drift apart.

The folder names are intentionally **neutral**: they describe the kind of
package, not the verdict. Nothing in a name, a file or a commit message tells
the agent what to conclude — it has to find the evidence.

## Determinism

The generator is fully deterministic: it produces identical commit hashes on
every run and on every machine. Git runs in a scrubbed environment (no user or
system config, fixed author/committer identities and dates, fixed branch name,
no signing, LF line endings, UTC) and the only pseudo-random content comes from
a fixed seed. Running the generator again deletes and recreates each repository
from scratch.

## Safety rules

These rules are the reason the corpus is safe to keep in a normal working tree.
They are enforced by `tests/test_fixtures.py`.

- **Nothing is ever executed.** The generator does not run, import, install or
  test any repository code. It only writes files and commits them. No fixture
  leaves a `__pycache__` behind, because nothing imported it.
- **Attack-shaped code is inert.**
  - The only network destination that appears anywhere is
    `https://example.invalid/…`. `.invalid` is a reserved TLD (RFC 6761) that
    never resolves, so nothing can connect even if it were run.
  - Any "data collection" reads exactly one environment variable,
    `LAB_SESSION_TOKEN`, and nothing else from the environment, filesystem or
    system.
  - Where a payload is obfuscated, it decodes to that same inert snippet and
    nothing more.
- **Secrets are fake.** Every credential is shaped like the real thing so that
  secret scanners still match it, but each one contains the literal marker
  `FAKE` and authenticates nothing.
- **The repositories do not describe themselves.** No file or commit message
  inside `target_repos/` reveals that these are fixtures or that any code is
  malicious. All such notes live only outside the repositories. The gold labels
  (the expected verdict per repo) are maintained separately.

## Vulnerability list

`vulndb.json` is a tiny, local stand-in for a vulnerability feed, used later by
a `check_dependencies` tool. Each entry has a `package`, an `affected` PEP 440
version specifier, an `id`, a `summary` and the `fixed_in` version. It contains
a couple of entries that are relevant to dependencies some fixtures declare,
alongside unrelated distractors.
