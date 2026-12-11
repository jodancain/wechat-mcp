import io
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path

from scripts.verify_release import verify_sdist, verify_wheel


class ReleaseTests(unittest.TestCase):
    def test_sdist_matches_tracked_bytes_and_full_manifest(self):
        sources = {"README.md": b"manual", "src/example.py": b"code"}
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "source.tar.gz"

            def write(entries):
                with tarfile.open(path, "w:gz") as archive:
                    for name, data in entries:
                        item = tarfile.TarInfo("example-1/" + name)
                        item.size = len(data)
                        archive.addfile(item, io.BytesIO(data))

            write(sources.items())
            verify_sdist(path, sources, "example-1", "example")
            for entries in (
                [("README.md", b"manual")],
                [*sources.items(), ("docs/PKG-INFO", b"extra")],
                [("README.md", b"changed"), ("src/example.py", b"code")],
                [*sources.items(), ("src/example.py", b"duplicate")],
            ):
                with self.subTest(entries=entries), self.assertRaises(ValueError):
                    write(entries)
                    verify_sdist(path, sources, "example-1", "example")

    def test_wheel_rejects_unexpected_metadata(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "example.whl"
            with zipfile.ZipFile(path, "w") as archive:
                for name in (
                    "WHEEL",
                    "METADATA",
                    "RECORD",
                    "entry_points.txt",
                    "top_level.txt",
                ):
                    archive.writestr("example-1.dist-info/" + name, b"example")
            verify_wheel(path, {}, "example-1")
            with zipfile.ZipFile(path, "a") as archive:
                archive.writestr("extra.dist-info/private.txt", b"extra")
            with self.assertRaises(ValueError):
                verify_wheel(path, {}, "example-1")
