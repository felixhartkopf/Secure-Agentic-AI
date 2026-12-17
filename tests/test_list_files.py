from agents.repo_trust.tools import count_file_suffixes, list_files


def test_sorted_relative_paths_and_byte_sizes(tmp_path):
    nested = tmp_path / "src" / "lib"
    nested.mkdir(parents=True)
    (tmp_path / "z.txt").touch()
    (nested / "a.py").write_bytes(b"\xc3\xa9")
    (tmp_path / "src.txt").write_bytes(b"abc")

    assert list_files(str(tmp_path)).splitlines() == [
        "src.txt (3 bytes)",
        "src/lib/a.py (2 bytes)",
        "z.txt (0 bytes)",
    ]


def test_skip_git_directories(tmp_path):
    for parent in (tmp_path, tmp_path / "nested"):
        objects = parent / ".git" / "objects"
        objects.mkdir(parents=True)
        (objects / "hidden").touch()
    (tmp_path / ".gitignore").touch()

    assert list_files(str(tmp_path)) == ".gitignore (0 bytes)"


def test_suffix_counts_skip_git(tmp_path):
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "hidden.py").touch()
    (tmp_path / "visible.py").touch()

    assert count_file_suffixes(str(tmp_path)) == {".py": 1}


def test_symlinks_show_raw_targets_without_traversal(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    (tmp_path / "outside").mkdir()
    (tmp_path / "outside" / "hidden").touch()
    (root / "link").symlink_to("../outside", target_is_directory=True)
    (root / "broken").symlink_to("./missing")

    assert list_files(str(root)).splitlines() == [
        "broken -> ./missing",
        "link -> ../outside",
    ]


def test_limit_counts_omitted_entries(tmp_path):
    for name in ("c", "b", "a"):
        (tmp_path / name).touch()

    assert list_files(str(tmp_path), max_results=1) == "a (0 bytes)\n... 2 entries omitted"


def test_missing_or_non_directory(tmp_path):
    path = tmp_path / "file"
    error = f"Error: Directory not found: {path}"
    assert list_files(str(path)) == error
    path.touch()
    assert list_files(str(path)) == error
