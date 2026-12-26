# SPDX-License-Identifier: GPL-3.0-or-later
"""Lower a bounded Mesa 25.2.8 SSA subset into HLSL + a load-only binding program.
Only for trusted local translation caches. Never persist guest buffer values.
"""

import argparse
import collections
import json
import re
import struct
from dataclasses import dataclass
from pathlib import Path

from .. import Refusal

COMP = "xyzw"
RAW = re.compile(r"%(\d+)(?: \([^()]*\))?(?:\.([xyzw]))?")
TYPES = re.compile(r"^(\d+)(?:x(\d+))?\s+%(\d+) = (.*)$")
TEX = {"tex", "txb", "txl", "txs", "txf"}
# Do not infer safety from dead results: stores, atomics and ordering
# instructions are effects even if the next operation never uses the SSA value.
INTRINSICS = {
    "@load_ubo",
    "@load_global",
    "@load_const_buf_base_addr_lvp",
    "@load_deref",
    "@ddx_fine",
    "@ddy_fine",
    "@bindless_image_load",
    "@load_view_index",
    "@load_vertex_id",
    "@load_instance_id",
    "@load_base_instance",
}


def require(test, msg):
    if not test:
        raise Refusal(msg)


def ty(n, base="uint"):
    return base + (str(n) if n > 1 else "")


def mask(n):
    return "." + COMP[:n] if n < 4 else ""


@dataclass
class Value:
    bits: int
    lanes: int
    op: str
    src: list
    text: str
    args: tuple = ()


def parse(data):
    require(0 < len(data) <= 180000 and data.isascii(), "IR budget")
    head = data.splitlines()[0].strip()
    require(head in ("shader: MESA_SHADER_FRAGMENT", "shader: MESA_SHADER_VERTEX"), "stage")
    vs = head.endswith("VERTEX")
    decl, values, program, branches, joins = {}, {}, [], [], {}
    block = -1
    for raw in data.splitlines():
        line = raw.split("//", 1)[0].strip()
        if not line:
            continue
        if line.startswith("decl_var "):
            if " shader_in " in line or " shader_out " in line:
                match = re.search(r" (float|vec[234]) #(\d+) \(([A-Z_0-9]+)\.([xyzw]+),", line)
                require(match, "io layout")
                if " shader_in " in line:
                    require(
                        " INTERP_MODE_NONE none " in line or " INTERP_MODE_NOPERSPECTIVE none " in line,
                        "interpolation",
                    )
                typ, ident, location, axes = match.groups()
                require(axes == COMP[: 1 if typ == "float" else int(typ[-1])], "io component base")
                decl[int(ident)] = (location, len(axes), "shader_in " in line, "NOPERSPECTIVE" in line)
            continue
        if line.startswith(("loop", "jump ")):
            raise Refusal("control flow")
        if line.startswith("block b"):
            block = int(line.split("block b")[1].split(":")[0])
            continue
        if block < 0:
            continue
        if line.startswith("if %"):
            match = re.fullmatch(r"if %(\d+) \{", line)
            require(match, "branch")
            cond = int(match[1])
            branches.append([cond, None])
            program.append(("if", cond))
            continue
        if line == "} else {":
            require(branches and branches[-1][1] is None, "misplaced else")
            branches[-1][1] = block
            program.append(("else",))
            continue
        if line == "}":
            if branches:
                pred, left = branches.pop()
                require(left is not None, "branch without else")
                joins[(left, block)] = pred
                program.append(("end",))
            continue
        if line.startswith(("@store_deref ", "@demote_if ")):
            program.append(("store" if line.startswith("@store") else "kill", refs(line), line))
            continue
        m = TYPES.fullmatch(line)
        require(m, "unhandled statement: " + line.split(" ", 1)[0][:20])
        bits, lanes, out, text = m.groups()
        bits = int(bits)
        n = int(lanes or "1")
        i = int(out)
        require(
            bits in (1, 8, 16, 32, 64) and 1 <= n <= 4 and i == len(values) and i < 4096, "SSA layout"
        )
        match = re.match(r"(?:\(([a-z0-9]+)\))?([@a-zA-Z0-9_]+)!?(?: |$)", text)
        require(match, "operation encoding")
        prim, op = match.groups()
        require(not op.startswith("@") or op in INTRINSICS, "effect or unknown intrinsic")
        require("volatile" not in text, "volatile access")
        r = refs(text)
        extra = ()
        if op == "load_const":
            extra = tuple(int(t, 16) for t in re.findall(r"0x([a-f0-9A-F]+)", text))
            require(len(extra) == n, "literal vector")
        if op == "deref_var":
            local = re.search(r"\(function_temp (float|vec[234])\[(\d+)\]\)$", text)
            if local:
                require(vs and 1 <= int(local[2]) <= 16, "local array layout")
                extra = ("array", 1 if local[1] == "float" else int(local[1][-1]), int(local[2]))
            else:
                match = re.search(r"&#(\d+) ", text)
                require(match and int(match[1]) in decl, "non-io deref")
                extra = decl[int(match[1])]
        if op == "deref_array":
            m = re.fullmatch(
                r"deref_array &\(\*%(\d+)\)\[(%?\d+)\] \(function_temp (?:float|vec[234])\)", text
            )
            require(m and int(m[1]) in values, "unsupported local deref")
            base = values[int(m[1])]
            require(base.op == "deref_var" and base.args[0] == "array", "nonlocal array")
            idx = m[2]
            if not idx.startswith("%"):
                require(int(idx) < base.args[2], "local array bounds")
            extra = (int(m[1]), idx, base.args[1])
        if op in TEX:
            require(prim in ("float32", "int32", "uint32"), "sampler result type")
            extra = tuple(
                re.findall(
                    r"\((texture_handle|sampler_handle|lod|coord|bias|ddx|ddy|offset|ms_index|comparator)\)",
                    text,
                )
            )
            require(len(extra) == len(r), "texture argument layout")
        if op == "phi":
            incoming = tuple(int(b) for b in re.findall(r"b(\d+):", text))
            require(incoming in joins and len(r) == 2, "non-structured phi")
            op = "bcsel"
            r.insert(0, (joins[incoming], None))
        for v, k in r:
            require(v in values and (k is None or k < values[v].lanes), "invalid SSA reference")
        values[i] = Value(bits, n, op, r, text, extra)
        program.append(("value", i))
    require(values and not branches, "incomplete shader")
    return vs, values, program


def refs(text):
    return [(int(a), COMP.index(b) if b else None) for a, b in RAW.findall(text)]


# Fixed-size VM instructions: RD registers are instruction indices. All operands
# must precede their consumer. 64-bit addresses never reach a D3D12 shader.
ABI = (
    "imm",
    "push",
    "address",
    "read",
    "pack",
    "add",
    "add64",
    "ult",
    "ine",
    "ieq",
    "shl",
    "shr",
    "and",
    "or",
    "select",
    "hi",
    "lo",
    "out",
    "texture",
    "subpass",
    "imul",
    "sign64",
    "umin",
    "umax",
    "slt",
    "neg",
    "not",
    "uge",
    "unpack16",
    "pack16",
)


class Binder:
    def __init__(self, values):
        self.v = values
        self.code = []
        self.memo = {}
        self.loads = {}
        self.images = {}
        self.ncb = 1
        self.subpass = False
        self.conditions = []

    def emit(self, op, a=0, b=0, c=0):
        require(len(self.code) < 4096, "binding program limit")
        self.code.append((ABI.index(op), a, b, c))
        return len(self.code) - 1

    def scalar(self, r, lane=0):
        i, channel = r
        v = self.v[i]
        k = channel if channel is not None else lane if v.lanes != 1 else 0
        require(k < v.lanes, "scalar lane")
        if (i, k) not in self.memo:
            self.memo[i, k] = self.lower(v, k)
        return self.memo[i, k]

    def lower(self, v, k):
        op, s = v.op, v.src
        get = lambda n, elt=k: self.scalar(s[n], elt)
        if op == "load_const":
            raw = v.args[k]
            return self.emit("imm", raw & 0xFFFFFFFF, raw >> 32)
        if op.startswith("vec"):
            return get(k, 0)
        if op == "@load_view_index":
            return self.emit("imm", 0)
        if op == "@load_ubo":
            require(self.v[s[0][0]].args == (0,), "non-push ubo")
            return self.emit("push", get(1), k * (v.bits // 8), v.bits // 8)
        if op == "@load_const_buf_base_addr_lvp":
            return self.emit("address", get(0))
        if op == "@load_global":
            require("readonly" in v.text and "volatile" not in v.text, "non-readonly memory")
            return self.emit("read", get(0), k * (v.bits // 8), v.bits // 8)
        if op == "pack_64_2x32":
            return self.emit("pack", get(0, 0), get(0, 1))
        if op == "pack_64_2x32_split":
            return self.emit("pack", get(0), get(1))
        if op == "unpack_32_2x16":
            return self.emit("unpack16", get(0, 0), k)
        if op == "pack_32_2x16":
            return self.emit("pack16", get(0, 0), get(0, 1))
        if op in ("b2i32", "mov"):
            return get(0)
        unary = {
            "u2u32": "lo",
            "u2u64": "lo",
            "i2i64": "sign64",
            "unpack_64_2x32_split_x": "lo",
            "unpack_64_2x32_split_y": "hi",
            "ineg": "neg",
            "inot": "not",
        }
        if op in unary:
            return self.emit(unary[op], get(0))
        binary = {
            "iadd": "add64" if v.bits == 64 else "add",
            "ult": "ult",
            "ine": "ine",
            "ieq": "ieq",
            "ishl": "shl",
            "ushr": "shr",
            "iand": "and",
            "ior": "or",
            "imul": "imul",
            "umin": "umin",
            "umax": "umax",
            "ilt": "slt",
            "uge": "uge",
        }
        if op in binary:
            return self.emit(binary[op], get(0), get(1))
        if op == "bcsel":
            return self.emit("select", get(0), get(1), get(2))
        raise Refusal("nonuniform address: " + op)

    def uniform(self, i):
        if i in self.loads:
            return self.loads[i]
        v = self.v[i]
        index = self.ncb
        require(v.bits <= 32 and index < 128, "constant layout")
        self.ncb += 1
        for lane in range(v.lanes):
            self.emit("out", self.scalar((i, lane)), index * 4 + lane)
        self.loads[i] = index
        return index

    def guarded(self, op, a, b, c):
        # A uniform branch may select an input attachment or an unrelated
        # texture. An unbound descriptor is legal on the non-taken arm only.
        require(len(self.conditions) == 1, "nested descriptor branch")
        cond, negative = self.conditions[0]
        guard = self.scalar((cond, None))
        entry = self.emit(op, a, b, c)
        code = self.code[entry][0] | ((guard + 1) << 16) | (int(negative) << 15)
        self.code[entry] = (code, a, b, c)

    def texture(self, r, sampler=None, guard=False):
        t = self.scalar(r)
        s = self.scalar(sampler) if sampler else 0xFFFFFFFF
        key = (t, s, tuple(self.conditions) if guard else ())
        if key not in self.images:
            idx = len(self.images)
            require(idx < 7, "texture limit")
            self.images[key] = idx
            (self.guarded if guard else self.emit)("texture", t, s, idx)
        return self.images[key]

    def previous(self, r):
        if not self.subpass:
            (self.guarded if self.conditions else self.emit)("subpass", self.scalar(r), 0, 0)
            self.subpass = True
        return 7

    def blob(self, vs, nattr, flags):
        header = struct.pack(
            "<8I", 0x31444D57, 1, int(vs), nattr, self.ncb, len(self.code), int(self.subpass), flags
        )
        return header + b"".join(struct.pack("<4I", *v) for v in self.code)


class Compiler:
    def __init__(self, text):
        self.vs, self.v, self.events = parse(text)
        self.binding = Binder(self.v)
        self.body = []
        self.used = set()
        self.attr = 0
        self.inputs = set()
        self.linear = set()
        self.outputs = set()
        self.arrays = {}
        self.flags = 0

    def need(self, r):
        ident = r[0]
        if ident in self.used:
            return
        self.used.add(ident)
        v = self.v[ident]
        if v.op == "@bindless_image_load":
            self.need(v.src[1])
            return
        if v.op == "@load_deref":
            ptr = self.v[v.src[0][0]]
            if ptr.op == "deref_array" and len(ptr.src) == 2:
                self.need(ptr.src[1])
            return
        if v.op in ("@load_ubo", "@load_global"):
            return
        for j, arg in enumerate(v.src):
            if v.op not in TEX or v.args[j] not in ("texture_handle", "sampler_handle"):
                self.need(arg)

    def raw(self, r):
        i, lane = r
        return f"v{i}" + ("." + COMP[lane] if lane is not None else "")

    def fp(self, r):
        bits = self.v[r[0]].bits
        require(bits in (16, 32), "fp source width")
        return ("asfloat" if bits == 32 else "f16tof32") + "(" + self.raw(r) + ")"

    def input(self, r, n):
        var = self.v[r[0]]
        if var.op == "deref_array":
            arr, idx, width = var.args
            size = self.v[arr].args[2]
            require(n == width and self.arrays.get(arr) == set(range(size)), "uninitialized array")
            if idx.startswith("%"):
                j = int(idx[1:])
                bound = self.v[j]
                require(
                    bound.op == "umin"
                    and any(
                        self.v[a[0]].op == "load_const" and self.v[a[0]].args[0] < size
                        for a in bound.src
                    ),
                    "unbounded dynamic index",
                )
                idx = f"v{j}"
            return f"arr{arr}[{idx}]"
        require(
            var.op == "deref_var" and var.args[0] != "array" and var.args[2] and var.args[1] == n,
            "input variable",
        )
        name = var.args[0]
        if self.vs:
            require(name.startswith("VERT_ATTRIB_GENERIC"), "vertex attribute")
            idx = int(name[19:])
            require(idx < 4, "attribute count")
            self.attr = max(self.attr, idx + 1)
            return f"vb.Load4(id*64u+{idx * 16}u)" + mask(n)
        if name == "VARYING_SLOT_POS":
            return "asuint(pin.pos)" + mask(n)
        require(name.startswith("VARYING_SLOT_VAR"), "interpolation")
        idx = int(name[16:])
        require(idx < 6, "varying index")
        self.inputs.add(idx)
        if var.args[3]:
            self.linear.add(idx)
        return "asuint(pin.uv" + str(idx) + ")" + mask(n)

    def store(self, refs, line):
        var = self.v[refs[0][0]]
        if var.op == "deref_array":
            arr, idx, width = var.args
            require(
                not self.binding.conditions
                and idx.isdecimal()
                and self.v[refs[1][0]].lanes == width
                and f"wrmask={COMP[:width]}," in line,
                "array store",
            )
            self.arrays.setdefault(arr, set()).add(int(idx))
            self.body.append(f"arr{arr}[{idx}]={self.raw(refs[1])};")
            return
        require(var.op == "deref_var" and not var.args[2] and len(refs) == 2, "store target")
        name, n, _, _ = var.args
        require(f"wrmask={COMP[:n]}," in line and self.v[refs[1][0]].lanes == n, "store mask")
        self.outputs.add(name)
        src = self.fp(refs[1])
        if self.vs:
            if name == "VARYING_SLOT_PSIZ":
                # Raster state admission excludes points.
                return
            if name == "VARYING_SLOT_POS":
                require(n == 4, "clip position")
                self.body.append(f"result.pos={src};")
            else:
                require(name.startswith("VARYING_SLOT_VAR") and int(name[16:]) < 6, "varying output")
                self.body.append(f"result.uv{int(name[16:])}{mask(n)}={src};")
        else:
            require(name == "FRAG_RESULT_DATA0" and n == 4, "non-color output")
            self.body.append(f"result={src};")

    def tex(self, v, i):
        require(not self.vs and v.bits == 32 and len(v.args) == len(set(v.args)), "texture stage")
        params = dict(zip(v.args, v.src))
        require("texture_handle" in params, "texture handle")
        idx = self.binding.texture(
            params["texture_handle"],
            params.get("sampler_handle"),
            bool(v.op == "txf" and self.binding.conditions),
        )
        if v.op == "txs":
            require(v.lanes == 2 and set(params) == {"texture_handle", "lod"}, "texture query")
            lod = params["lod"]
            require(self.v[lod[0]].args == (0,), "nonzero mip query")
            self.body.append(f"t{idx}.GetDimensions(v{i}.x,v{i}.y);")
            return None
        require(v.lanes == 4 and v.text.startswith("(float32)") and "coord" in params, "texture shape")
        cr = params["coord"]
        require(self.v[cr[0]].lanes == 2 and cr[1] is None, "coordinate dimension")
        if v.op == "txf":
            require(set(params) == {"texture_handle", "coord", "lod"}, "fetch parameters")
            return f"asuint(t{idx}.Load(int3(asint({self.raw(cr)}),asint({self.raw(params['lod'])}))))"
        require("sampler_handle" in params, "missing sampler")
        op = {"tex": "Sample", "txb": "SampleBias", "txl": "SampleLevel"}[v.op]
        names = {"texture_handle", "sampler_handle", "coord"}
        extra = ""
        if v.op != "tex":
            arg = "bias" if v.op == "txb" else "lod"
            names.add(arg)
            require(arg in params, "sampler lod")
            extra = "," + self.fp(params[arg])
        require(set(params) == names, "sampler operands")
        return f"asuint(t{idx}.{op}(s{idx},{self.fp(cr)}{extra}))"

    def expression(self, i):
        v = self.v[i]
        op, n, b, s = v.op, v.lanes, v.bits, v.src
        r = lambda j: self.raw(s[j])
        f = lambda j: self.fp(s[j])

        def fp(expr):
            require(b in (16, 32), "float destination")
            return ("f32tof16" if b == 16 else "asuint") + "(" + expr + ")"

        if op == "load_const":
            a = [f"0x{x:x}u" for x in v.args]
            return a[0] if n == 1 else f"{ty(n)}(" + ",".join(a) + ")"
        if op == "@load_deref":
            return self.input(s[0], n)
        if op in ("@load_ubo", "@load_global"):
            return f"k[{self.binding.uniform(i)}]" + mask(n)
        if op == "@load_view_index":
            return "0u"
        if op == "@load_vertex_id" and self.vs:
            self.flags |= 1
            return "id+k[0].y"
        if op in ("@load_instance_id", "@load_base_instance") and self.vs:
            self.flags |= 2
            return "0u"
        if op == "@bindless_image_load":
            require(
                not self.vs
                and "image_dim=Subpass," in v.text
                and "image_array=false," in v.text
                and n == 4,
                "other image access",
            )
            require("dest_type=float32" in v.text and len(s) == 4, "subpass data type")
            idx = self.binding.previous(s[0])
            return f"asuint(t{idx}.Load(int3(int2({r(1)}.xy),0)))"
        if op in TEX:
            return self.tex(v, i)
        if op.startswith("vec"):
            return f"{ty(n)}(" + ",".join(self.raw(a) for a in s) + ")"
        if op in ("mov", "b2i32", "u2u32"):
            return r(0)
        if op == "bcsel":
            require(self.v[s[0][0]].lanes == 1 or s[0][1] is not None, "vector select")
            return f"({r(0)}!=0u?{r(1)}:{r(2)})"
        if op == "unpack_32_2x16":
            return f"uint2({r(0)}&65535u,{r(0)}>>16u)"
        if op == "pack_32_2x16":
            return f"({r(0)}.x|({r(0)}.y<<16u))"
        if op in ("f2f16", "f2f32"):
            return fp(f(0))
        if op in ("b2f16", "b2f32", "u2f32"):
            return fp(f"float({r(0)})")
        if op in ("i2f16", "i2f32"):
            return fp(f"float(asint({r(0)}))")
        if op == "f2u32":
            return f"uint({f(0)})"
        if op == "f2i32":
            return f"asuint(int({f(0)}))"
        binary = {"fmul": "*", "fadd": "+", "fdiv": "/"}
        if op in binary:
            return fp(f"{f(0)}{binary[op]}{f(1)}")
        if op in ("fmin", "fmax", "fpow"):
            return fp(f"{op[1:]}({f(0)},{f(1)})")
        if op in ("flt", "fge", "feq", "fneu"):
            symbol = {"flt": "<", "fge": ">=", "feq": "==", "fneu": "!="}[op]
            return f"uint({f(0)}{symbol}{f(1)})"
        if op == "fneg":
            return fp("-" + f(0))
        if op == "frcp":
            return fp("1.0f/" + f(0))
        fun = {
            "fabs": "abs",
            "ffloor": "floor",
            "fsqrt": "sqrt",
            "flog2": "log2",
            "fexp2": "exp2",
            "fsign": "sign",
            "frsq": "rsqrt",
            "@ddx_fine": "ddx_fine",
            "@ddy_fine": "ddy_fine",
        }
        if op == "fsign":
            return fp(f"float(sign({f(0)}))")
        if op in fun:
            if op.startswith("@"):
                self.flags |= 4
            return fp(f"{fun[op]}({f(0)})")
        if op in ("ieq", "ine", "ult", "uge"):
            symbol = {"ieq": "==", "ine": "!=", "ult": "<", "uge": ">="}[op]
            return f"uint({r(0)}{symbol}{r(1)})"
        if op == "ishr":
            return f"asuint(asint({r(0)}) >> ({r(1)}&31u))"
        if op == "ilt":
            return f"uint(asint({r(0)})<asint({r(1)}))"
        if op in ("umin", "umax"):
            return f"{op[1:]}({r(0)},{r(1)})"
        if op == "ineg":
            return f"0u-{r(0)}"
        if op == "inot":
            return f"~{r(0)}" + ("&1u" if b == 1 else "")
        binary = {"ishl": "<<", "ushr": ">>", "iand": "&", "ior": "|", "iadd": "+", "imul": "*"}
        if op in binary:
            require(b in (1, 32), "narrow integer arithmetic")
            return f"{r(0)}{binary[op]}{r(1)}"
        raise Refusal("unsupported per-invocation op " + op)

    def lower(self):
        try:
            return self._emit()
        except (IndexError, KeyError, TypeError, RecursionError, OverflowError) as err:
            raise Refusal("unsupported SSA layout") from err

    def transform(self):
        """Optional proof of a four-row affine-in-attributes position expression.
        The actual vertex program still runs on the GPU. This only bounds transfers.
        """
        positions = [
            q
            for q in self.events
            if q[0] == "store" and self.v[q[1][0][0]].args[0] == "VARYING_SLOT_POS"
        ]
        require(len(positions) == 1 and not any(t[0] == "if" for t in self.events), "complex transform")

        def coeff(ref, index=0):
            i, ch = ref
            v = self.v[i]
            n = index if ch is None and v.lanes > 1 else (ch or 0)
            require(n < v.lanes and v.bits == 32, "non-float")
            if v.op in ("@load_ubo", "@load_global") and i in self.binding.loads:
                return "scale", self.binding.loads[i] * 4 + n
            if v.op == "@load_deref":
                var = self.v[v.src[0][0]]
                if var.op == "deref_var" and str(var.args[0]).startswith("VERT_ATTRIB_GENERIC"):
                    return "attribute", int(var.args[0][19:]) * 4 + n
            raise Refusal("non-affine coefficient")

        def terms(ref, component=0, depth=0):
            require(depth < 9, "transform depth")
            i, ch = ref
            v = self.v[i]
            lane = component if ch is None and v.lanes > 1 else (ch or 0)
            require(lane < v.lanes and v.bits == 32, "transform type")
            if v.op == "vec4":
                return terms(v.src[lane], 0, depth + 1)
            if v.op == "fadd":
                return terms(v.src[0], lane, depth + 1) + terms(v.src[1], lane, depth + 1)
            if v.op == "fmul":
                a, b = sorted([coeff(v.src[0], lane), coeff(v.src[1], lane)])
                require(a[0] == "attribute" and b[0] == "scale", "nonlinear")
                return [(a[1], b[1])]
            tag, x = coeff(ref, lane)
            return [(x, 512) if tag == "attribute" else (16, x)]

        ops = []
        for j in range(4):
            row = terms(positions[0][1][1], j)
            require(1 <= len(row) <= 5, "transform length")
            for attr, constant in row:
                ops.append((30, j, attr, constant))
        return ops

    def _emit(self):
        for event in self.events:
            if event[0] == "store":
                self.need(event[1][1])
            elif event[0] == "kill":
                self.need(event[1][0])
            elif event[0] == "if":
                self.need((event[1], None))
        declarations = [
            f"{ty(v.args[1])} arr{i}[{v.args[2]}];"
            for i, v in self.v.items()
            if v.op == "deref_var" and v.args[0] == "array"
        ]
        for event in self.events:
            kind = event[0]
            if kind == "value":
                i = event[1]
                if i not in self.used:
                    continue
                v = self.v[i]
                require(v.bits <= 32, "shader 64-bit arithmetic")
                declarations.append(f"{ty(v.lanes)} v{i}=0;")
                expr = self.expression(i)
                if expr is not None:
                    self.body.append(f"v{i}={expr};")
            elif kind == "if":
                self.binding.conditions.append((event[1], False))
                self.body.append(f"if(v{event[1]}!=0u){{")
            elif kind == "else":
                self.binding.conditions[-1] = (self.binding.conditions[-1][0], True)
                self.body.append("}else{")
            elif kind == "end":
                self.binding.conditions.pop()
                self.body.append("}")
            elif kind == "kill":
                require(not self.vs, "vertex discard")
                self.body.append("if(" + self.raw(event[1][0]) + "!=0u)discard;")
            elif kind == "store":
                self.store(event[1], event[2])
        require(
            ("VARYING_SLOT_POS" if self.vs else "FRAG_RESULT_DATA0") in self.outputs, "missing result"
        )
        interface = (
            "struct Link { float4 pos:SV_Position; "
            + "".join(
                ("noperspective " if x in self.linear else "") + f"float4 uv{x}:TEXCOORD{x};"
                for x in range(6)
            )
            + " };"
        )
        code = [interface, "cbuffer Params: register(b0) {uint4 k[128];};"]
        if self.vs:
            require(not self.binding.images, "vertex texture")
            code += [
                "ByteAddressBuffer vb: register(t8);",
                "Link main(uint id:SV_VertexID){ Link result=(Link)0;",
            ]
            self.body.append("result.pos.y*=asfloat(k[0].x);")
        else:
            for t in range(8):
                code.append(f"Texture2D<float4> t{t}:register(t{t}); SamplerState s{t}:register(s{t});")
            code.append("float4 main(Link pin):SV_Target0{float4 result=0;")
        hlsl = "\n".join(code + declarations + self.body + ["return result;", "}", ""])
        if self.vs:
            try:
                proof = self.transform()
                if len(self.binding.code) + len(proof) <= 4096:
                    self.binding.code.extend(proof)
            except Refusal:
                pass
        return hlsl, self.binding.blob(self.vs, self.attr, self.flags)


def build(source, out, limit=180000):
    out.mkdir(parents=True, exist_ok=True)
    counts = collections.Counter()
    for file in sorted(source.glob("*.nir")):
        k = file.stem
        require(
            re.fullmatch(r"[0-9a-f]{64}", k) and file.is_file() and not file.is_symlink(), "cache key"
        )
        try:
            require(file.stat().st_size <= limit, "IR size limit")
            c = Compiler(file.read_text())
            hlsl, blob = c.lower()
        except Refusal as e:
            counts[str(e)] += 1
            continue
        stage = "vs" if c.vs else "ps"
        (out / (k + "." + stage + ".hlsl")).write_text(hlsl)
        (out / (k + ".bind")).write_bytes(blob)
        counts[stage] += 1
    print(json.dumps(counts, sort_keys=True))
    return counts


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source", type=Path)
    ap.add_argument("output", type=Path)
    args = ap.parse_args()
    build(args.source, args.output)
