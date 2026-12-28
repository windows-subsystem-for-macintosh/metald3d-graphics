# SPDX-License-Identifier: GPL-3.0-or-later
import os
import struct
import tempfile
import unittest
from pathlib import Path

from metald3d.wsm.cache import BinaryCache


@unittest.skipUnless(os.name == "posix", "WSL filesystem required")
class LocalCacheTests(unittest.TestCase):
    key = "b" * 64
    binary = b"DXBC" + bytes(28)
    plan = struct.pack("<8I", 0x31444D57, 1, 0, 0, 1, 0, 0, 0)

    def setUp(self):
        self.work = tempfile.TemporaryDirectory()
        self.addCleanup(self.work.cleanup)
        self.path = Path(self.work.name) / "cache"
        self.cache = BinaryCache(self.path, "image-A/compiler-A")
        self.assertTrue(self.cache.enabled)

    def put(self):
        self.assertTrue(self.cache.put(self.key, False, self.binary, self.plan))

    def test_round_trip_and_stage(self):
        self.put()
        other = BinaryCache(self.path, "image-A/compiler-A")
        self.assertEqual(other.get(self.key, False), (self.binary, self.plan))
        self.assertIsNone(other.get(self.key, True))
        f = next(self.path.iterdir())
        self.assertEqual(f.stat().st_mode & 0o777, 0o600)
        self.assertFalse(self.cache.put(self.key, True, self.binary, self.plan))

    def test_compiler_change(self):
        self.put()
        self.assertIsNone(BinaryCache(self.path, "new version").get(self.key, False))

    def test_corrupt(self):
        self.put()
        f = next(self.path.iterdir())
        data = f.read_bytes()
        f.write_bytes(data[:-1] + b"\xff")
        self.assertIsNone(self.cache.get(self.key, False))

    def test_symlink_and_privacy(self):
        link = Path(self.work.name) / "link"
        link.symlink_to(self.path, target_is_directory=True)
        self.assertFalse(BinaryCache(link, "v").enabled)
        self.path.chmod(0o755)
        self.assertFalse(BinaryCache(self.path, "v").enabled)

    def test_budget(self):
        self.cache.limit = 60
        self.assertFalse(self.cache.put(self.key, False, self.binary, self.plan))

    def test_invalid_key(self):
        with self.assertRaises(ValueError):
            self.cache.get("../anything", False)
