# SPDX-License-Identifier: GPL-3.0-or-later
"""Test the PE architecture gate independently from any external compiler."""

import struct
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from unittest import TestCase

spec = spec_from_file_location(
    "package_replay", Path(__file__).resolve().parents[1] / "tools" / "package_replay.py"
)
package = module_from_spec(spec)
spec.loader.exec_module(package)


def synthetic(machine=0xAA64, flags=0x22, magic=0x20B):
    # Non-executable header with space for a section table.
    data = bytearray(64 + 24 + 240 + 40)
    data[:2] = b"MZ"
    struct.pack_into("<I", data, 60, 64)
    struct.pack_into("<4sHH", data, 64, b"PE\0\0", machine, 1)
    struct.pack_into("<HHH", data, 84, 240, flags, magic)
    return data


class ArchitectureGate(TestCase):
    def test_machine(self):
        for arch, machine in (("arm64", 0xAA64), ("x64", 0x8664)):
            package.check_pe(synthetic(machine), arch)
            for wrong in (0x014C, 0xA641, 0x8664 if arch == "arm64" else 0xAA64):
                with self.assertRaises(ValueError):
                    package.check_pe(synthetic(wrong), arch)

    def test_truncation(self):
        header = synthetic()
        for n in range(len(header)):
            with self.assertRaises(ValueError):
                package.check_pe(header[:n], "arm64")

    def test_invalid_image_types(self):
        for data in (synthetic(flags=0x2022), synthetic(flags=0), synthetic(magic=0x10B)):
            with self.assertRaises(ValueError):
                package.check_pe(data, "arm64")

    def test_bad_offset(self):
        header = synthetic()
        for off in (0, 63, 100, 0xFFFFFFFF):
            struct.pack_into("<I", header, 60, off)
            with self.assertRaises(ValueError):
                package.check_pe(header, "arm64")
