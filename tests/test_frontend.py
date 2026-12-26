# SPDX-License-Identifier: GPL-3.0-or-later
import os
from hashlib import sha256
from pathlib import Path
from struct import pack
from unittest import TestCase

from metald3d import Library, Refusal, translate


def synthetic():
    # Purpose-built reader test data, not executable LLVM.
    bitcode = b"BC\xc0\xde" + bytes(12)
    wrapped = pack("<5I", 0x0B17C0DE, 0, 20, len(bitcode), 0xFFFFFFFF) + bitcode

    def tag(t, v):
        return t + pack("<H", len(v)) + v

    payload = (
        tag(b"NAME", b"case0\0")
        + tag(b"TYPE", b"\2")
        + tag(b"HASH", sha256(wrapped).digest())
        + tag(b"OFFT", bytes(24))
        + tag(b"MDSZ", pack("<Q", len(wrapped)))
        + b"ENDT"
    )
    base = 96 + len(payload)
    return (
        b"MTLB\1\x80\2\0"
        + bytes(8)
        + pack("<9Q", base + len(wrapped), 88, len(payload) + 4, 0, 0, 0, 0, base, len(wrapped))
        + pack("<II", 1, len(payload) + 4)
        + payload
        + wrapped
    )


class ContainerTests(TestCase):
    def test_read(self):
        lib = Library(synthetic())
        self.assertEqual(lib.entries["case0"].stage, "kernel")
        self.assertEqual(len(lib.entries["case0"].bitcode), 16)

    def test_truncation(self):
        orig = synthetic()
        for n in range(len(orig)):
            with self.assertRaises(Refusal):
                Library(orig[:n])

    def test_hash(self):
        b = synthetic()
        with self.assertRaisesRegex(Refusal, "hash"):
            Library(b[:-1] + b"1")

    def test_bad_record(self):
        for bad in [b"____", b"MDSZ"]:
            with self.assertRaises(Refusal):
                Library(synthetic().replace(b"OFFT", bad))

    def test_nonportable_symbol(self):
        with self.assertRaises(Refusal):
            Library(synthetic().replace(b"case0", b"../xx"))


IR = """target triple = "air64_v28-apple-macosx26.6.0"
define void @scale(ptr addrspace(1) %src, ptr addrspace(1) %dst, i32 %i) local_unnamed_addr #0 {
entry:
  %z = zext i32 %i to i64
  %a = getelementptr inbounds i32, ptr addrspace(1) %src, i64 %z
  %b = getelementptr inbounds i32, ptr addrspace(1) %dst, i64 %z
  %x = load i32, ptr addrspace(1) %a, align 4
  %y = mul i32 %x, 19
  %r = add i32 %y, 17
  store i32 %r, ptr addrspace(1) %b, align 4
  ret void
}
!air.kernel = !{!4}
!4 = !{ptr @scale, !5, !6}
!5 = !{}
!6 = !{!7, !8, !9}
!7 = !{i32 0, !"air.buffer", !"air.location_index", i32 0, i32 1, !"air.read", !"air.arg_type_name", !"uint"}
!8 = !{i32 1, !"air.buffer", !"air.location_index", i32 1, i32 1, !"air.read_write", !"air.arg_type_name", !"uint"}
!9 = !{i32 2, !"air.thread_position_in_grid", !"air.arg_type_name", !"uint"}
"""


class LoweringTests(TestCase):
    def test_different_symbols_and_values(self):
        src, meta = translate(IR, "scale", "kernel")
        self.assertIn("* 19u", src)
        self.assertIn("+ 17u", src)
        self.assertNotIn("triple_plus_one", src)
        self.assertEqual(meta["bindings"], [["buffer", 0, "t0"], ["buffer", 1, "u1"]])
        self.assertEqual(meta["profile"], "cs_6_0")

    def test_reject_unimplemented(self):
        with self.assertRaises(Refusal):
            translate(IR.replace("mul i32", "sdiv i32"), "scale", "kernel")

    def test_no_input_write(self):
        with self.assertRaises(Refusal):
            translate(IR.replace("%b, align", "%a, align"), "scale", "kernel")

    def test_poison(self):
        with self.assertRaises(Refusal):
            translate(IR.replace("%x, 19", "%x, poison"), "scale", "kernel")

    def test_wrong_entry(self):
        with self.assertRaises(Refusal):
            translate(IR, "absent", "kernel")
        with self.assertRaises(Refusal):
            translate(IR, "scale", "vertex")

    def test_metadata_follows_references(self):
        decoy = '!55 = !{i32 1, !"air.unrelated"}\n'
        src, desc = translate(IR.replace("!air.kernel", decoy + "!air.kernel"), "scale", "kernel")
        self.assertIn("RWByteAddressBuffer", src)
        self.assertEqual(desc["bindings"][1][2], "u1")
        with self.assertRaises(Refusal):
            translate(IR.replace("!7, !8, !9", "!7, !9, !8"), "scale", "kernel")

    def test_lanes(self):
        with self.assertRaises(Refusal):
            translate(IR.replace("i32 %x, 19", "i32 %x, <i32 1, i32 2>"), "scale", "kernel")

    def test_bad_count(self):
        b = bytearray(synthetic())
        b[88:92] = pack("<I", 0xFFFFFFFF)
        with self.assertRaises(Refusal):
            Library(b)

    def test_missing_store_target(self):
        with self.assertRaises(Refusal):
            translate(IR.replace("%b, align", "%undefined, align"), "scale", "kernel")

    def test_budget_and_control_flow(self):
        with self.assertRaises(Refusal):
            translate(IR.replace("entry:", "entry:\n" + "  br label %loop\n" * 256), "scale", "kernel")
        with self.assertRaises(Refusal):
            translate(IR.replace("ret void", "br label %loop"), "scale", "kernel")

    def test_fixture_optional(self):
        if not os.getenv("METALD3D_TEST_LIBRARY"):
            self.skipTest("local G2 .metallib not supplied")
        lib = Library.read(Path(os.environ["METALD3D_TEST_LIBRARY"]))
        self.assertEqual(len(lib.entries), 23)
        for name in lib.entries:
            f = lib.entries[name]
            src, desc = translate(f.llvm(os.getenv("LLVM_DIS", "llvm-dis-18")), f.name, f.stage)
            self.assertIn("main(", src)
            self.assertEqual(desc["name"], name)
