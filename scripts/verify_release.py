"""Check release archives against the staged source and write SHA-256 sums."""

import hashlib
import re
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
PRIVATE_NAMES = {".env", "node_modules", "__pycache__", ".git"}
PRIVATE_SUFFIX = {
    ".db",
    ".sqlite",
    ".sqlite3",
    ".log",
    ".gguf",
    ".safetensors",
    ".pem",
    ".pfx",
    ".key",
    ".mp3",
    ".wav",
    ".mp4",
}
GENERATED = {
    "PKG-INFO",
    "setup.cfg",
    "dependency_links.txt",
    "entry_points.txt",
    "requires.txt",
    "top_level.txt",
    "SOURCES.txt",
}
PATTERNS = [
    re.compile(x)
    for x in (
        rb"-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----",
        rb"(?:gh[pousr]_|github_pat_)[A-Za-z0-9_]{30,}",
        rb"wxid_[A-Za-z0-9]{8,}",
        rb"(?i)(?:[C-Z]:[/\\]Users[/\\](?!example[/\\])[^/\\\s]+[/\\]|[C-Z]:[/\\]MovedFromC[/\\])",
    )
]


def audit(name, data):
    path = PurePosixPath(name)
    if (
        path.is_absolute()
        or ".." in path.parts
        or PRIVATE_NAMES.intersection(path.parts)
        or path.suffix.lower() in PRIVATE_SUFFIX
    ):
        raise ValueError("Disallowed release path: " + name)
    if len(data) > 3_000_000 or any(pattern.search(data) for pattern in PATTERNS):
        raise ValueError("Inspect release content: " + name)


def verify(directory):
    tracked = (
        subprocess.check_output(["git", "-C", str(ROOT), "ls-files", "-z"])
        .decode()
        .split("\0")
    )
    sources = {f for f in tracked if f}
    if not sources:
        raise ValueError("Run after staging the source")
    for name in sources:
        p = ROOT / name
        if p.is_symlink():
            raise ValueError("Unexpected source symlink")
        audit(name, p.read_bytes())
    wheels = list(directory.glob("*.whl"))
    tarballs = list(directory.glob("*.tar.gz"))
    if len(wheels) != 1 or len(tarballs) != 1:
        raise ValueError("Expected exactly one wheel and one sdist")
    with zipfile.ZipFile(wheels[0]) as z:
        for name in z.namelist():
            data = z.read(name)
            audit(name, data)
            source = "src/" + name
            if source in sources:
                if (ROOT / source).read_bytes() != data:
                    # Git may normalize text line endings during checkout.
                    if (ROOT / source).read_bytes().replace(
                        b"\r\n", b"\n"
                    ) != data.replace(b"\r\n", b"\n"):
                        raise ValueError("Divergent wheel content: " + name)
            elif ".dist-info/" not in name:
                raise ValueError("Unknown wheel entry: " + name)
        required = {
            p.removeprefix("src/") for p in sources if p.startswith("src/wechat_mcp/")
        }
        if not required.issubset(z.namelist()):
            raise ValueError("Incomplete wheel")
    with tarfile.open(tarballs[0], "r:gz") as t:
        for item in t.getmembers():
            if item.isdir():
                continue
            if not item.isfile():
                raise ValueError("Unexpected archive entry")
            name = "/".join(PurePosixPath(item.name).parts[1:])
            audit(name, t.extractfile(item).read())
            if name not in sources and PurePosixPath(name).name not in GENERATED:
                raise ValueError("Unknown sdist entry: " + name)
    checks = []
    for path in (wheels[0], tarballs[0]):
        checks.append(hashlib.sha256(path.read_bytes()).hexdigest() + "  " + path.name)
    (directory / "SHA256SUMS.txt").write_text(
        "\n".join(checks) + "\n", encoding="ascii"
    )
    print("Verified", len(sources), "source files, wheel and sdist")


if __name__ == "__main__":
    verify(Path(sys.argv[1] if len(sys.argv) > 1 else "dist"))
