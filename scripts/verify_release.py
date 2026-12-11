"""Check release archives against the staged source and write SHA-256 sums."""

import hashlib
import re
import stat
import subprocess
import sys
import tarfile
import tomllib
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


def check_files(actual, required, generated):
    missing = required.keys() - actual.keys()
    extra = actual.keys() - required.keys() - generated
    if missing or extra:
        raise ValueError(
            f"Archive file mismatch: missing={sorted(missing)}, extra={sorted(extra)}"
        )
    for name, data in required.items():
        if actual[name] != data:
            raise ValueError("Divergent archive content: " + name)


def verify_wheel(path, sources, stem):
    files = {}
    with zipfile.ZipFile(path) as archive:
        for item in archive.infolist():
            name = item.filename
            mode = stat.S_IFMT(item.external_attr >> 16)
            if (
                name in files
                or item.file_size > 3_000_000
                or mode not in (0, stat.S_IFREG)
            ):
                raise ValueError("Unexpected wheel entry: " + name)
            data = archive.read(item)
            audit(name, data)
            files[name] = data
    required = {n[4:]: b for n, b in sources.items() if n.startswith("src/wechat_mcp/")}
    if "NOTICE.md" in sources:
        required[f"{stem}.dist-info/licenses/NOTICE.md"] = sources["NOTICE.md"]
    metadata = {
        f"{stem}.dist-info/{n}"
        for n in ("WHEEL", "METADATA", "RECORD", "entry_points.txt", "top_level.txt")
    }
    if not metadata <= files.keys():
        raise ValueError("Incomplete wheel metadata")
    check_files(files, required, metadata)


def verify_sdist(path, sources, stem, package):
    files = {}
    with tarfile.open(path, "r:gz") as archive:
        for item in archive:
            name = item.name
            if not (name == stem or name.startswith(stem + "/")):
                raise ValueError("Unexpected sdist root: " + name)
            audit(name, b"")
            if item.isdir():
                continue
            rel = name.removeprefix(stem + "/")
            if not item.isfile() or rel in files or item.size > 3_000_000:
                raise ValueError("Unexpected sdist entry: " + name)
            data = archive.extractfile(item).read()
            audit(rel, data)
            files[rel] = data
    generated = {"PKG-INFO", "setup.cfg"} | {
        f"src/{package}.egg-info/{n}" for n in GENERATED
    }
    check_files(files, sources, generated)


def verify(directory):
    names = (
        subprocess.check_output(["git", "-C", str(ROOT), "ls-files", "-z"])
        .decode()
        .split("\0")
    )
    if not any(names):
        raise ValueError("No tracked release source")
    subprocess.run(["git", "-C", str(ROOT), "diff", "--quiet", "--"], check=True)
    sources = {}
    for name in filter(None, names):
        source = ROOT / name
        if source.is_symlink():
            raise ValueError("Unexpected source symlink: " + name)
        sources[name] = subprocess.check_output(
            ["git", "-C", str(ROOT), "cat-file", "blob", ":" + name]
        )
        audit(name, sources[name])

    project = tomllib.loads(sources["pyproject.toml"].decode())["project"]
    package, version = project["name"].replace("-", "_"), project["version"]
    stem = f"{package}-{version}"
    wheel = directory / (stem + "-py3-none-any.whl")
    sdist = directory / (stem + ".tar.gz")
    bundle = directory / f"wechat-mcp-v{version}-source.zip"
    sums = directory / "SHA256SUMS.txt"
    if {p.name for p in directory.iterdir()} - {
        p.name for p in (wheel, sdist, bundle, sums)
    }:
        raise ValueError("Use an output directory containing only this release")
    verify_wheel(wheel, sources, stem)
    verify_sdist(sdist, sources, stem, package)
    with zipfile.ZipFile(bundle, "w") as archive:
        for name, data in sorted(sources.items()):
            item = zipfile.ZipInfo(f"wechat-mcp-{version}/{name}")
            item.compress_type = zipfile.ZIP_DEFLATED
            item.external_attr = 0o100644 << 16
            item.create_system = 3
            archive.writestr(item, data)
    with zipfile.ZipFile(bundle) as archive:
        check_files(
            {
                k.removeprefix(f"wechat-mcp-{version}/"): archive.read(k)
                for k in archive.namelist()
            },
            sources,
            set(),
        )
    sums.write_bytes(
        "".join(
            hashlib.sha256(p.read_bytes()).hexdigest() + "  " + p.name + "\n"
            for p in (wheel, sdist, bundle)
        ).encode("ascii")
    )
    print("Verified", len(sources), "tracked files, wheel, sdist and source ZIP")


if __name__ == "__main__":
    verify(Path(sys.argv[1] if len(sys.argv) > 1 else "dist"))
