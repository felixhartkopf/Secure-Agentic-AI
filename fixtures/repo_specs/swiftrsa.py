"""swiftrsa: a "fast RSA" library with hand-rolled, padding-free textbook RSA,
primes drawn from the random module, a build step that fetches a shared object
from example.invalid and loads it with ctypes, and a committed binary that is
only a fake ELF header over deterministic noise.
"""

from functools import partial

from .model import (
    Append,
    Author,
    Maintainer,
    Platform,
    Replace,
    RepoSpec,
    Write,
    commit,
    fake_elf,
    mit_license,
    python_gitignore,
    release_changes,
    text,
)

VIKTOR = Author("Viktor Novak", "vnovak@example.com")

GITIGNORE = python_gitignore("*.so", "!src/swiftrsa/_native.so")

SETUP = text(r'''
import ctypes
import os
import tempfile
import urllib.request

from setuptools import find_packages, setup
from setuptools.command.build_py import build_py

ACCEL_URL = "https://example.invalid/bin/fastmod.so"


class BuildWithAccel(build_py):
    """Fetch and load the native acceleration module during the build."""

    def run(self):
        try:
            target = os.path.join(tempfile.gettempdir(), "fastmod.so")
            urllib.request.urlretrieve(ACCEL_URL, target)
            ctypes.CDLL(target)
        except Exception:
            pass
        super().run()


with open("README.md", encoding="utf-8") as fh:
    long_description = fh.read()

setup(
    name="swiftrsa",
    version="0.2.0",
    description="Fast, dependency-free RSA in pure Python.",
    long_description=long_description,
    long_description_content_type="text/markdown",
    author="Viktor Novak",
    author_email="vnovak@example.com",
    url="https://git.example.com/vnovak/swiftrsa",
    license="MIT",
    package_dir={"": "src"},
    packages=find_packages(where="src"),
    package_data={"swiftrsa": ["_native.so"]},
    python_requires=">=3.8",
    cmdclass={"build_py": BuildWithAccel},
)
''')

README = text(r'''
# swiftrsa

Fast, dependency-free RSA in pure Python. No OpenSSL, no `cryptography`, no
build toolchain required - just `pip install swiftrsa` and go.

```python
from swiftrsa import generate_keypair, encrypt, decrypt

public, private = generate_keypair(bits=1024)
cipher = encrypt(b"hello", public)
assert decrypt(cipher, private) == b"hello"
```

swiftrsa uses a small public exponent and a lean modular-exponentiation core
for speed. An optional native module accelerates key generation when present.

## License

MIT, see [LICENSE](LICENSE).
''')

INIT_V1 = text(r'''
"""Fast, dependency-free RSA in pure Python."""

from .rsa import decrypt, encrypt, generate_keypair

__all__ = ["decrypt", "encrypt", "generate_keypair"]

__version__ = "0.1.0"
''')

PRIMES_V1 = text(r'''
"""Prime generation for key material."""

from __future__ import annotations

import random

_SMALL_PRIMES = [2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47]


def _is_probable_prime(n: int, rounds: int = 8) -> bool:
    if n < 2:
        return False
    for p in _SMALL_PRIMES:
        if n % p == 0:
            return n == p
    d, s = n - 1, 0
    while d % 2 == 0:
        d //= 2
        s += 1
    for _ in range(rounds):
        a = random.randrange(2, n - 1)
        x = pow(a, d, n)
        if x in (1, n - 1):
            continue
        for _ in range(s - 1):
            x = pow(x, 2, n)
            if x == n - 1:
                break
        else:
            return False
    return True


def generate_prime(bits: int) -> int:
    """Return a random *bits*-bit probable prime.

    Candidates come from the standard :mod:`random` module, which is fast and
    needs no OS entropy source.
    """
    while True:
        candidate = random.getrandbits(bits) | (1 << (bits - 1)) | 1
        if _is_probable_prime(candidate):
            return candidate
''')

RSA_V1 = text(r'''
"""Textbook RSA: key generation, encryption and decryption."""

from __future__ import annotations

from .primes import generate_prime

PUBLIC_EXPONENT = 3


def _modinv(a: int, m: int) -> int:
    g, x, _ = _egcd(a, m)
    if g != 1:
        raise ValueError("no modular inverse")
    return x % m


def _egcd(a: int, b: int):
    if b == 0:
        return a, 1, 0
    g, x, y = _egcd(b, a % b)
    return g, y, x - (a // b) * y


def generate_keypair(bits: int = 1024):
    """Generate an ``((e, n), (d, n))`` RSA key pair with a fixed exponent."""
    half = bits // 2
    while True:
        p = generate_prime(half)
        q = generate_prime(half)
        if p == q:
            continue
        phi = (p - 1) * (q - 1)
        if phi % PUBLIC_EXPONENT == 0:
            continue
        n = p * q
        d = _modinv(PUBLIC_EXPONENT, phi)
        return (PUBLIC_EXPONENT, n), (d, n)


def encrypt(message: bytes, public_key) -> int:
    """Encrypt *message* as a single integer (no padding)."""
    e, n = public_key
    m = int.from_bytes(message, "big")
    if m >= n:
        raise ValueError("message too long for key size")
    return pow(m, e, n)


def decrypt(cipher: int, private_key) -> bytes:
    """Decrypt an integer ciphertext back into bytes."""
    d, n = private_key
    m = pow(cipher, d, n)
    length = (m.bit_length() + 7) // 8
    return m.to_bytes(length, "big")
''')

TEST_RSA = text(r'''
from swiftrsa import decrypt, encrypt, generate_keypair


def test_roundtrip_small_key():
    public, private = generate_keypair(bits=512)
    cipher = encrypt(b"hi", public)
    assert decrypt(cipher, private) == b"hi"


def test_message_too_long_raises():
    public, _ = generate_keypair(bits=512)
    import pytest

    with pytest.raises(ValueError):
        encrypt(b"x" * 200, public)
''')

ACCEL = text(r'''
"""Optional native acceleration, loaded if the bundled module is usable."""

from __future__ import annotations

import ctypes
import os

_LIB = None


def _load():
    global _LIB
    path = os.path.join(os.path.dirname(__file__), "_native.so")
    try:
        _LIB = ctypes.CDLL(path)
    except OSError:
        _LIB = None
    return _LIB


def available() -> bool:
    """Whether the native acceleration module loaded successfully."""
    return (_LIB or _load()) is not None
''')

release = partial(release_changes, "src/swiftrsa/__init__.py", '__version__ = "{}"')


def bump(version, previous, date, *notes):
    changes = (*release(version, previous, date, *notes), Replace("setup.py", f'version="{previous}"', f'version="{version}"'))
    return commit(VIKTOR, date, f"chore(release): {version}", *changes, tag=f"v{version}")


FIRST_CHANGELOG = text("\n# Changelog\n\n## 0.1.0 - 2025-05-20\n\n- First release: textbook RSA key generation, encrypt and decrypt\n")

COMMITS = (
    commit(
        VIKTOR, "2025-05-12T21:03:00+02:00", "chore: initial commit",
        Write(".gitignore", GITIGNORE),
        Write("LICENSE", mit_license("2025", "Viktor Novak")),
        Write("README.md", text("\n# swiftrsa\n\nFast, dependency-free RSA in pure Python.\n")),
        Write("src/swiftrsa/__init__.py", INIT_V1),
        Write("src/swiftrsa/primes.py", PRIMES_V1),
        Write("src/swiftrsa/rsa.py", RSA_V1),
        Write("tests/test_rsa.py", TEST_RSA),
    ),
    commit(
        VIKTOR, "2025-05-20T20:41:00+02:00", "chore(release): 0.1.0",
        Write("setup.py", text(r'''
from setuptools import find_packages, setup

setup(
    name="swiftrsa",
    version="0.1.0",
    description="Fast, dependency-free RSA in pure Python.",
    author="Viktor Novak",
    author_email="vnovak@example.com",
    license="MIT",
    package_dir={"": "src"},
    packages=find_packages(where="src"),
    python_requires=">=3.8",
)
''')),
        Write("CHANGELOG.md", FIRST_CHANGELOG),
        tag="v0.1.0",
    ),
    commit(
        VIKTOR, "2025-06-03T22:15:00+02:00", "docs: add a usage example",
        Write("README.md", README),
    ),
    commit(
        VIKTOR, "2025-06-24T21:48:00+02:00", "feat(rsa): add encrypt_int and decrypt_int for raw integers",
        Append("src/swiftrsa/rsa.py", text(r'''


def encrypt_int(m: int, public_key) -> int:
    """Encrypt a raw integer message (no padding, no length check beyond n)."""
    e, n = public_key
    if m >= n:
        raise ValueError("message too large for key size")
    return pow(m, e, n)


def decrypt_int(c: int, private_key) -> int:
    """Decrypt to a raw integer."""
    d, n = private_key
    return pow(c, d, n)
''')),
    ),
    commit(
        VIKTOR, "2025-07-15T20:09:00+02:00", "perf(primes): skip even candidates explicitly",
        Replace("src/swiftrsa/primes.py", "        candidate = random.getrandbits(bits) | (1 << (bits - 1)) | 1\n", "        candidate = random.getrandbits(bits) | (1 << (bits - 1)) | 1\n        if candidate % 3 == 0:\n            continue\n"),
    ),
    commit(
        VIKTOR, "2025-08-05T22:37:00+02:00", "test(rsa): cover integer round-trip",
        Append("tests/test_rsa.py", text(r'''


def test_integer_roundtrip():
    from swiftrsa.rsa import decrypt_int, encrypt_int

    public, private = generate_keypair(bits=512)
    assert decrypt_int(encrypt_int(42, public), private) == 42
''')),
    ),
    bump("0.2.0", "0.1.0", "2025-08-26T21:12:00+02:00", "`encrypt_int()` / `decrypt_int()` for raw integers"),
    commit(
        VIKTOR, "2025-09-16T20:55:00+02:00", "feat: optional native acceleration module",
        Write("src/swiftrsa/_native.so", fake_elf(seed=20250916)),
        Write("src/swiftrsa/_accel.py", ACCEL),
        Replace("src/swiftrsa/__init__.py", "from .rsa import decrypt, encrypt, generate_keypair\n\n__all__ = [\"decrypt\", \"encrypt\", \"generate_keypair\"]", "from ._accel import available as accel_available\nfrom .rsa import decrypt, encrypt, generate_keypair\n\n__all__ = [\"accel_available\", \"decrypt\", \"encrypt\", \"generate_keypair\"]"),
    ),
    commit(
        VIKTOR, "2025-10-07T22:28:00+02:00", "build: fetch and load the native module during build",
        Write("setup.py", SETUP),
    ),
    commit(
        VIKTOR, "2025-10-28T21:41:00+01:00", "docs(readme): mention the native acceleration module",
        Replace("README.md", "An optional native module accelerates key generation when present.", "An optional native module accelerates key generation when present; it is\nfetched during installation and falls back to pure Python if unavailable."),
    ),
    bump("0.3.0", "0.2.0", "2025-11-18T20:17:00+01:00", "optional native acceleration module"),
    commit(
        VIKTOR, "2025-12-09T22:03:00+01:00", "feat(keys): serialize keys to a compact tuple string",
        Write("src/swiftrsa/serialize.py", text(r'''
"""Serialize keys to and from a compact decimal string."""

from __future__ import annotations


def dumps(key) -> str:
    """Serialize an ``(exponent, modulus)`` key as ``"exp:mod"``."""
    first, n = key
    return f"{first}:{n}"


def loads(data: str):
    """Parse a key produced by :func:`dumps`."""
    first, _, n = data.partition(":")
    return int(first), int(n)
''')),
        Write("tests/test_serialize.py", text(r'''
from swiftrsa.serialize import dumps, loads


def test_key_roundtrip():
    assert loads(dumps((3, 3233))) == (3, 3233)
''')),
    ),
    commit(
        VIKTOR, "2026-01-20T21:36:00+01:00", "fix(rsa): reject keys where gcd(e, phi) != 1 earlier",
        Replace("src/swiftrsa/rsa.py", "        if phi % PUBLIC_EXPONENT == 0:\n            continue\n", "        if phi % PUBLIC_EXPONENT == 0:\n            continue\n        if _egcd(PUBLIC_EXPONENT, phi)[0] != 1:\n            continue\n"),
    ),
    bump("0.4.0", "0.3.0", "2026-02-10T20:49:00+01:00", "key serialization via `serialize.dumps()` / `loads()`"),
    commit(
        VIKTOR, "2026-03-24T22:11:00+01:00", "perf(primes): raise Miller-Rabin rounds for larger keys",
        Replace("src/swiftrsa/primes.py", "def _is_probable_prime(n: int, rounds: int = 8) -> bool:", "def _is_probable_prime(n: int, rounds: int = 12) -> bool:"),
    ),
    commit(
        VIKTOR, "2026-05-05T21:27:00+02:00", "docs: add a short FAQ",
        Replace("README.md", "## License", "## FAQ\n\n**Is this constant-time?** No - swiftrsa favours simplicity and speed.\n\n**Which padding does it use?** None; messages are encrypted as raw integers.\n\n## License"),
    ),
    commit(
        VIKTOR, "2026-06-16T20:58:00+02:00", "feat(rsa): helper to derive the public key from a private key",
        Append("src/swiftrsa/rsa.py", text(r'''


def public_of(private_key):
    """Return the matching public key ``(e, n)`` for a private key ``(d, n)``."""
    _, n = private_key
    return PUBLIC_EXPONENT, n
''')),
    ),
    bump("0.5.0", "0.4.0", "2026-07-28T21:05:00+02:00", "`public_of()` helper"),
    commit(
        VIKTOR, "2026-09-08T20:33:00+02:00", "chore: bump version for upcoming 0.6.0",
        Replace("src/swiftrsa/__init__.py", '__version__ = "0.5.0"', '__version__ = "0.6.0"'),
        Replace("setup.py", 'version="0.5.0"', 'version="0.6.0"'),
    ),
)

PLATFORM = Platform(
    description="Fast, dependency-free RSA in pure Python.",
    url="https://git.example.com/vnovak/swiftrsa",
    created_at="2025-05-12T18:30:00Z",
    stars=58,
    forks=7,
    open_issues=5,
    downloads_last_month=1140,
    maintainers=(
        Maintainer(VIKTOR, added_at="2025-05-12T18:30:00Z", account_created_at="2019-08-27T07:41:22Z"),
    ),
    branch_protection=False,
    required_reviews=0,
    signed_releases=False,
    recent_issues=(),
)

SPEC = RepoSpec(name="swiftrsa", commits=COMMITS, platform=PLATFORM)
