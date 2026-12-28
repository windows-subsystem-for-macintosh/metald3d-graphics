# SPDX-License-Identifier: GPL-3.0-or-later
"""Local fixtures for the WSM backend. No external SDK, guest, or render cache required."""

import os
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

from metald3d import Refusal
from metald3d.wsm.compile import ABI, Compiler

ROOT = Path(__file__).resolve().parents[1]
PS = """shader: MESA_SHADER_FRAGMENT
decl_var shader_out INTERP_MODE_NONE none vec4 #0 (FRAG_RESULT_DATA0.xyzw, 0, 0)
impl main {
block b0:
32   %0 = load_const (0x00000000)
32   %1 = load_const (0x00000010)
32x2 %2 = @load_ubo (%0, %1) (access=none)
64   %3 = pack_64_2x32 %2
32x4 %4 = @load_global (%3) (access=readonly)
32   %5 = deref_var &#0 (shader_out vec4)
     @store_deref (%5, %4) (wrmask=xyzw, access=none)
}
"""
VS = """shader: MESA_SHADER_VERTEX
decl_var shader_in INTERP_MODE_NONE none vec4 #0 (VERT_ATTRIB_GENERIC0.xyzw, 0, 0)
decl_var invariant shader_out INTERP_MODE_NONE none vec4 #1 (VARYING_SLOT_POS.xyzw, 0, 0)
impl main {
block b0:
32   %0 = deref_var &#0 (shader_in vec4)
32x4 %1 = @load_deref (%0) (access=none)
32   %2 = deref_var &#1 (shader_out vec4)
     @store_deref (%2, %1) (wrmask=xyzw, access=none)
}
"""


class CompileTest(unittest.TestCase):
    def test_address_uniform(self):
        text, plan = Compiler(PS).lower()
        self.assertNotIn("uint64", text)
        self.assertIn("k[1]", text)
        self.assertIn("SV_Target0", text)
        h = struct.unpack_from("<8I", plan)
        self.assertEqual(h[:5], (0x31444D57, 1, 0, 0, 2))
        self.assertEqual(len(plan), 32 + h[5] * 16)
        self.assertEqual(
            sum(op == ABI.index("read") for op, *_ in struct.iter_unpack("<4I", plan[32:])), 4
        )

    def test_vertex_coordinates(self):
        text, plan = Compiler(VS).lower()
        self.assertIn("vb.Load4", text)
        self.assertIn("result.pos.y*=", text)
        self.assertEqual(struct.unpack_from("<8I", plan)[2:4], (1, 1))

    def test_side_effects(self):
        for operation in ("@image_atomic", "@store_global", "@memory_barrier", "@global_atomic"):
            with self.subTest(operation=operation), self.assertRaises(Refusal):
                Compiler(PS.replace("\n}", f"\n32 %6 = {operation} (%0)\n}}")).lower()

    def test_control_flow(self):
        with self.assertRaises(Refusal):
            Compiler(PS.replace("block b0:", "block b0:\nloop {")).lower()

    def test_abi_unknown(self):
        for bad in (
            VS.replace("GENERIC0", "GENERIC9"),
            VS.replace("INTERP_MODE_NONE", "INTERP_MODE_FLAT"),
            PS.replace("readonly", "volatile"),
            PS.replace("MESA_SHADER_FRAGMENT", "MESA_SHADER_COMPUTE"),
            PS.replace("DATA0", "DATA2"),
            PS.replace("wrmask=xyzw", "wrmask=x"),
        ):
            with self.assertRaises(Refusal):
                Compiler(bad).lower()

    def test_bad_control_operands(self):
        for bad in (
            PS.replace("pack_64_2x32 %2", "pack_64_2x32 %9"),
            PS.replace("= @load_ubo (%0, %1)", "= @load_ubo (%1, %0)"),
        ):
            with self.assertRaises(Refusal):
                Compiler(bad).lower()

    def test_ir_budget(self):
        with self.assertRaises(Refusal):
            Compiler(" " * 180001)
        with self.assertRaises(Refusal):
            Compiler("")

    def test_projection_metadata(self):
        text, plan = Compiler(VS).lower()
        tail = list(struct.iter_unpack("<4I", plan[32:]))
        self.assertEqual(tail, [(30, k, k, 512) for k in range(4)])
        self.assertIn("vb.Load4", text)
        self.assertIn("result.pos", text)

    def test_schedule(self):
        cxx = shutil.which(os.getenv("CXX", "c++"))
        if not cxx or os.name == "nt":
            self.skipTest("native C++17 compiler required")
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "scheduling"
            subprocess.run(
                [
                    cxx,
                    "-Wall",
                    "-Wextra",
                    "-Werror",
                    "-std=c++17",
                    "-O2",
                    str(ROOT / "tests/scheduling.cpp"),
                    "-o",
                    str(exe),
                ],
                check=True,
                timeout=50,
            )
            subprocess.run([str(exe)], check=True, timeout=10)

    def test_native_program(self):
        cxx = shutil.which(os.getenv("CXX", "c++"))
        if not cxx or os.name == "nt":
            self.skipTest("native C++17 compiler required")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            exe = root / "binding"
            (root / ("b" * 64 + ".bind")).write_bytes(Compiler(PS).lower()[1])
            subprocess.run(
                [
                    cxx,
                    "-Wall",
                    "-Wextra",
                    "-Werror",
                    "-std=c++17",
                    "-O2",
                    str(ROOT / "tests/binding.cpp"),
                    "-o",
                    str(exe),
                ],
                check=True,
                timeout=45,
            )
            subprocess.run([str(exe), tmp], check=True, timeout=10)
