# SPDX-License-Identifier: GPL-3.0-or-later
"""Small, deliberately rejecting straight-line AIR 2.x -> HLSL compiler.

SSA vector lanes are tracked separately so poison in an intermediate shuffle
does not become an invented value at an observable output.
"""

import math
import re
import struct

from . import abi, extended
from .container import Refusal, require

ID = r"%[a-zA-Z0-9._]+"
T = r"(?:half|float|i32|<[234] x (?:half|float|i32)>)"
TYPES = {
    "float": "float",
    "half": "float",
    "<4 x half>": "float4",
    "i32": "uint",
    **{f"<{n} x {t}>": h + str(n) for n in (2, 3, 4) for t, h in [("float", "float"), ("i32", "uint")]},
}
ENTRY = {"kernel": "cs_6_0", "vertex": "vs_6_0", "fragment": "ps_6_0"}


def split(text):
    """Split only top-level commas in a typed LLVM operand list."""
    items = []
    depth = 0
    start = 0
    for i, c in enumerate(text):
        if c in "(<[{":
            depth += 1
        elif c in ")>]}":
            depth -= 1
        elif c == "," and depth == 0:
            items.append(text[start:i].strip())
            start = i + 1
        require(0 <= depth < 20, "bad operand nesting")
    require(depth == 0, "unbalanced operands")
    if text[start:].strip():
        items.append(text[start:].strip())
    return items


def constant(s, kind):
    if s in ("poison", "undef"):
        return None
    if re.fullmatch(r"0xH[0-9A-Fa-f]{4}", s):
        return repr(struct.unpack(">e", bytes.fromhex(s[3:]))[0]) + "f"
    if kind == "uint":
        require(re.fullmatch(r"-?\d{1,10}", s), "bad integer")
        return str(int(s) & 0xFFFFFFFF) + "u"
    if re.fullmatch(r"0x[0-9A-Fa-f]{16}", s):
        f = struct.unpack(">d", bytes.fromhex(s[2:]))[0]
    else:
        require(re.fullmatch(r"-?\d+(\.\d+)?([eE][-+]?\d+)?", s), "bad float")
        f = float(s)
    require(math.isfinite(f), "nonfinite constant")
    return repr(f) + "f"


def count(typ):
    return int(typ[-1]) if typ[-1].isdigit() else 1


class Lower:
    def __init__(self, stage):
        require(stage in ENTRY, "unknown stage")
        self.stage = stage
        self.decl = []
        self.body = []
        self.values = {}
        self.ptr = {}
        self.arrays = {}
        self.bindings = []
        self.ret = False
        self.texture = None
        self.read = None
        self.base = {
            "kernel": "uint3 tid : SV_DispatchThreadID",
            "vertex": "uint vid : SV_VertexID",
            "fragment": "float4 pos : SV_Position",
        }[stage]

    def emit(self, key, typ, value):
        name = "r" + str(len(self.body))
        self.body.append(f"{typ} {name} = {value};")
        self.values[key] = [name] if count(typ) == 1 else [name + "." + c for c in "xyzw"[: count(typ)]]

    def lanes(self, x, typ):
        n = count(typ)
        if x in self.values:
            val = self.values[x]
        elif x in ("poison", "undef"):
            val = [None] * n
        elif x == "zeroinitializer":
            val = ["0"] * n
        elif x.startswith("<") and x.endswith(">"):
            val = [constant(z.split(" ", 1)[1], typ[:-1]) for z in split(x[1:-1])]
        else:
            val = [constant(x, typ)]
        require(len(val) == n, "lane count mismatch")
        return val

    def expr(self, x, typ):
        v = self.lanes(x, typ)
        require(None not in v, "poison used in arithmetic or output")
        return v[0] if len(v) == 1 else typ + "(" + ", ".join(v) + ")"

    def typed(self, op):
        m = re.fullmatch("(" + T + ") (.+)", op)
        require(m, "unsupported typed operand: " + op[:80])
        return self.expr(m[2], TYPES[m[1]])

    def texture_decl(self, name, kind):
        require(
            self.texture is None and self.stage in ("kernel", "fragment"),
            "need exactly one texture SRV",
        )
        self.texture = name
        self.decl.append("Texture2D<float4> image0 : register(t1);")
        self.bindings.append([kind, 0, "t1"])

    def param(self, idx, name, kind, desc):
        if extended.parameter(self, name, kind, desc):
            return
        if kind in ("thread_position_in_grid", "vertex_id", "position"):
            require(
                kind
                == {"kernel": "thread_position_in_grid", "vertex": "vertex_id", "fragment": "position"}[
                    self.stage
                ],
                "wrong system value",
            )
            if kind == "position":
                self.values[name] = ["pos." + c for c in "xyzw"]
            else:
                require('!"uint"' in desc, "only 1D uint ID")
                self.values[name] = ["tid.x" if self.stage == "kernel" else "vid"]
        elif kind == "buffer":
            slot = int(re.search(r'"air.location_index", i32 (\d+)', desc)[1])
            ty = re.search(r'"air.arg_type_name", !"([^"]+)"', desc)[1]
            if self.stage == "fragment" and ty in ("Uniforms", "float4") and slot in (0, 1):
                require('!"air.read"' in desc, "uniform must be read only")
                self.decl.append(f"cbuffer Args{slot} : register(b{slot}) {{ float4 uniform{slot}; }};")
                self.ptr[name] = ("uniform", f"uniform{slot}", "0")
                reg = f"b{slot}"
            elif slot == 0 and (
                (ty == "uint" and self.stage == "kernel") or (ty == "float2" and self.stage == "vertex")
            ):
                require('!"air.read"' in desc, "only read-only input supported")
                self.decl.append("ByteAddressBuffer input0 : register(t0);")
                self.ptr[name] = ("in", "input0", "0")
                reg = "t0"
            elif self.stage == "kernel" and ty == "uint" and slot == 1 and '!"air.read_write"' in desc:
                self.decl.append("RWByteAddressBuffer output1 : register(u1);")
                self.ptr[name] = ("out", "output1", "0")
                reg = "u1"
            else:
                raise Refusal("unsupported Metal buffer layout")
            self.bindings.append(["buffer", slot, reg])
        elif (
            kind == "texture"
            and '"air.location_index", i32 0,' in desc
            and '!"texture2d<float, read>"' in desc
        ):
            self.texture_decl(name, kind)
        elif kind == "render_target" and '!"air.render_target", i32 0,' in desc:
            self.texture_decl(name, "previous-pass-color")
            self.emit(name, "float4", "image0.Load(int3(int2(pos.xy),0))")
        else:
            raise Refusal("unsupported argument: " + kind)

    def call(self, key, op):
        m = re.fullmatch(r"(?:tail )?call (?:fast )?(.+?) @air\.([\w.]+)\((.*)\)(?: #\d+)?", op)
        require(m, "unsupported call")
        ty, fn, params = m.groups()
        args = split(params)
        if extended.call(self, key, fn, args):
            return
        if fn.startswith("get_") and fn.endswith("_texture_2d"):
            require(
                fn in ("get_width_texture_2d", "get_height_texture_2d")
                and args[0].endswith(" " + self.texture)
                and args[1] == "i32 0",
                "texture dimensions",
            )
            dest = "dim" + str(len(self.body))
            self.body.append(f"uint2 {dest}; image0.GetDimensions({dest}.x,{dest}.y);")
            self.values[key] = [dest + (".x" if "width" in fn else ".y")]
            return
        if fn == "get_read_sampler" and not params:
            self.read = key
            return
        if fn == "read_texture_2d.v4f32":
            require(
                len(args) == 6
                and args[0].endswith(" " + self.texture)
                and args[1].endswith(" " + self.read)
                and args[3:5] == ["<2 x i32> zeroinitializer", "i32 0"]
                and args[5] in ("i32 0", "i32 1"),
                "nontrivial texture read",
            )
            self.emit(key, "float4", "image0.Load(int3(" + self.typed(args[2]) + ",0))")
            return
        intr = {
            "fast_fmin.f32": "min",
            "fast_fmax.f32": "max",
            "fast_fabs.v2f32": "abs",
            "fast_fmax.v2f32": "max",
            "dot.v2f32": "dot",
            "fast_sqrt.f32": "sqrt",
            "fast_clamp.f32": "clamp",
            "convert.u.v2i32.f.v2f32": "uint2",
            "convert.f.v2f32.u.v2i32": "float2",
            "min.u.v2i32": "min",
            "convert.f.f32.u.i32": "float",
        }
        require(fn in intr, "unsupported AIR intrinsic: " + fn)
        self.emit(key, TYPES[ty], intr[fn] + "(" + ", ".join(map(self.typed, args)) + ")")

    def op(self, line):
        require(not self.ret, "operation after return")
        line = re.split(r", !\w", line)[0]
        key = None
        if " = " in line:
            key, line = line.split(" = ", 1)
        if extended.instruction(self, key, line, split):
            return
        if line.startswith(("call ", "tail call ")):
            return self.call(key, line)
        if m := re.fullmatch(r"zext i32 (" + ID + r") to i64", line):
            self.values[key] = [self.expr(m[1], "uint")]  # indices only, allocation limited to 32 bits
        elif line.startswith("getelementptr inbounds "):
            a = split(line[len("getelementptr inbounds ") :])
            src = a[1].split()[-1]
            if src in self.arrays:
                require(len(a) == 4 and a[2] == "i64 0", "bad constant GEP")
                self.ptr[key] = (
                    "array",
                    self.arrays[src],
                    self.expr(a[3].removeprefix("i64 "), "uint"),
                )
            else:
                kind, base, offset = self.ptr[src]
                require(offset == "0", "nested GEP")
                if kind == "uniform":
                    require(
                        a[0] == "%struct.Uniforms" and a[2:] == ["i64 0", "i32 0"],
                        "unsupported struct field",
                    )
                    self.ptr[key] = self.ptr[src]
                else:
                    require(
                        len(a) == 3 and a[0] in ("i32", "<2 x float>", "i8", "<4 x float>"),
                        "unsupported element stride",
                    )
                    self.ptr[key] = (kind, base, self.expr(a[2].removeprefix("i64 "), "uint"))
        elif line.startswith("load "):
            a = split(line[5:])
            ty = TYPES[a[0]]
            kind, base, offset = self.ptr[a[1].split()[-1]]
            if kind == "tile" and ty == "uint2" or kind == "uniform" and ty == "float4":
                rhs = base
            elif kind == "array" and ty == "float2":
                rhs = f"{base}[{offset}]"
            elif kind == "in" and ty == "float2":
                rhs = f"asfloat({base}.Load2(8u * {offset}))"
            elif kind == "in" and ty == "uint":
                rhs = f"{base}.Load(4u * {offset})"
            else:
                raise Refusal("invalid load")
            self.emit(key, ty, rhs)
        elif line.startswith("store i32 "):
            a = split(line[6:])
            kind, base, offset = self.ptr[a[1].split()[-1]]
            require(kind == "out", "non-writable destination")
            self.body.append(f"{base}.Store(4u * {offset},{self.typed(a[0])});")
        elif m := re.fullmatch(
            r"(add|mul|urem|fmul|fadd|fsub|udiv|fdiv|shl|sub|or) (?:fast )?(" + T + ") (.+)", line
        ):
            typ = TYPES[m[2]]
            x, y = split(m[3])
            symbol = {
                "add": "+",
                "mul": "*",
                "urem": "%",
                "fmul": "*",
                "fadd": "+",
                "fsub": "-",
                "udiv": "/",
                "fdiv": "/",
                "shl": "<<",
                "sub": "-",
                "or": "|",
            }[m[1]]
            result = self.expr(x, typ) + " " + symbol + " " + self.expr(y, typ)
            if m[2] == "half":
                result = "f16tof32(f32tof16(" + result + "))"
            self.emit(key, typ, result)
        elif line.startswith("shufflevector "):
            a, b, c = split(line[14:])

            def vec(v):
                m = re.fullmatch("(" + T + ") (.+)", v)
                require(m, "shuffle operand")
                return self.lanes(m[2], TYPES[m[1]])

            operands = vec(a) + vec(b)
            self.values[key] = [None if k is None else operands[int(k.rstrip("u"))] for k in vec(c)]
        elif line.startswith(("insertelement ", "extractelement ")):
            code, rest = line.split(" ", 1)
            args = split(rest)
            m = re.fullmatch("(" + T + ") (.+)", args[0])
            lanes = self.lanes(m[2], TYPES[m[1]]).copy()
            idx = int(args[-1].split()[1])
            require(0 <= idx < len(lanes), "lane index")
            if code == "insertelement":
                lanes[idx] = self.typed(args[1])
                self.values[key] = lanes
            else:
                self.values[key] = [lanes[idx]]
        elif (
            m := re.fullmatch(
                r"insertvalue <\{ <4 x float> \}> undef, <4 x float> (" + ID + r"), 0", line
            )
        ) or (m := re.fullmatch(r"extractvalue \{ <4 x float>, i8 \} (" + ID + r"), 0", line)):
            self.values[key] = self.values[m[1]]
        elif line.startswith("ret "):
            self.ret = True
            if self.stage == "kernel":
                require(line == "ret void", "invalid return")
            else:
                m = re.fullmatch(r"ret (?:<4 x float>|<\{ <4 x float> \}>) (.+)", line)
                require(m, "unsupported output")
                self.body.append("return " + self.expr(m[1], "float4") + ";")
        else:
            raise Refusal("unsupported op: " + line[:100])

    def build(self, ir, name):
        require('target triple = "air64' in ir, "not AIR64")
        extended.init(self, ir)
        metadata = abi.arguments(ir, self.stage, name)
        for m in re.finditer(
            r"^(@[\w.]+) = .*?constant \[(\d+) x <2 x float>\] \[(.*)\], align 8$", ir, re.MULTILINE
        ):
            arr = "arr" + str(len(self.arrays))
            vals = [self.typed(v) for v in split(m[3])]
            require(len(vals) == int(m[2]) <= 1024, "array count")
            self.arrays[m[1]] = arr
            self.decl.append("static const float2 " + arr + "[] = {" + ", ".join(vals) + "};")
        m = re.search(
            r"^define [^\n]*?@" + re.escape(name) + r"\(([^\n]*)\) [^\n]*\{\nentry:\n(.*?)^}",
            ir,
            re.MULTILINE | re.DOTALL,
        )
        require(m, "unsupported entry point")
        params = split(m[1])
        require(len(params) == len(metadata), "metadata length mismatch")
        for i, (arg, (kind, desc)) in enumerate(zip(params, metadata)):
            self.param(i, arg.split()[-1], kind, desc)
        require(len(m[2].splitlines()) <= 256, "function too large")
        for raw in m[2].splitlines():
            line = raw.strip()
            if line:
                self.op(line)
        require(self.ret, "missing return")
        sig = {
            "kernel": "[numthreads(64,1,1)]\nvoid main(@)",
            "vertex": "float4 main(@) : SV_Position",
            "fragment": "float4 main(@) : SV_Target0",
        }[self.stage]
        if self.stage == "kernel":
            sig = sig.replace("64,1,1", ",".join(map(str, self.threads)))
        if self.output_type:
            sig = "Output main(@)"
        sig = sig.replace("@", ", ".join([self.base] + self.extra_args))
        return "\n".join(self.decl + [sig + " {"] + ["    " + s for s in self.body] + ["}", ""])


def translate(ir, name, stage):
    driver = Lower(stage)
    try:
        text = driver.build(ir, name)
    except (IndexError, KeyError, AttributeError, TypeError, ValueError) as e:
        if isinstance(e, Refusal):
            raise
        raise Refusal("unsupported typed IR structure: " + str(e)[:100]) from e
    return text, {
        "name": name,
        "stage": stage,
        "profile": ENTRY[stage],
        "bindings": driver.bindings,
        "threads": driver.threads if stage == "kernel" else None,
    }
