# SPDX-License-Identifier: GPL-3.0-or-later
"""Additional lowering for packed stage outputs, FP16 rounding and static resource layouts."""

import re

from .container import Refusal, require

MRT = "<{ <4 x half>, <4 x half>, float }>"
VARYING = "<{ <4 x float>, <2 x float> }>"
OUTPUTS = {
    MRT: [("float4", "SV_Target0"), ("float4", "SV_Target1"), ("float", "SV_Target2")],
    VARYING: [("float4", "SV_Position"), ("float2", "TEXCOORD0")],
}
# These two constant sampler descriptions are from our own Metal test library.
SAMPLERS = {34901797601017929: ("nearest", 0), 34901797601020489: ("linear", 1)}


def init(d, ir):
    d.aggregate = {}
    d.arrays_local = set()
    d.output_type = None
    d.write_texture = None
    d.extra_args = []
    d.threads = (64, 1, 1)
    d.indirect = None
    d.sampler_states = {
        key: int(code)
        for key, code in re.findall(
            r"^(@[\w.]+) = internal addrspace\(2\) constant \[2 x i64\] \[i64 (\d+), i64 0\]",
            ir,
            re.MULTILINE,
        )
    }
    for typ, fields in OUTPUTS.items():
        if f"define {typ} @" in ir:
            require(
                (d.stage == "vertex" and typ == VARYING) or (d.stage == "fragment" and typ == MRT),
                "unexpected output",
            )
            d.output_type = typ
            d.decl.append(
                "struct Output { "
                + " ".join(f"{t} field{i} : {semantic};" for i, (t, semantic) in enumerate(fields))
                + " };"
            )


def parameter(d, name, kind, desc):
    if kind == "thread_position_in_grid" and d.stage == "kernel" and '!"uint2"' in desc:
        d.threads = (8, 8, 1)
        d.values[name] = ["tid.x", "tid.y"]
    elif (
        kind == "vertex_input"
        and d.stage == "vertex"
        and '!"float2"' in desc
        and '"air.location_index", i32 0,' in desc
    ):
        d.extra_args.append("uint2 attr0 : TEXCOORD0")
        d.emit(name, "float2", "float2(attr0)")
        d.bindings.append(["attribute-uint2", 0, "TEXCOORD0"])
    elif (
        kind == "fragment_input"
        and d.stage == "fragment"
        and '!"float2"' in desc
        and '!"air.perspective"' in desc
    ):
        d.extra_args.append("float2 texcoord0 : TEXCOORD0")
        d.values[name] = ["texcoord0.x", "texcoord0.y"]
    elif kind == "sample_id" and d.stage == "fragment" and '!"uint"' in desc:
        d.extra_args.append("uint sampleIndex : SV_SampleIndex")
        d.values[name] = ["sampleIndex"]
    elif (
        kind == "buffer"
        and d.stage == "vertex"
        and '!"uint2"' in desc
        and '"air.location_index", i32 1,' in desc
    ):
        d.decl.append("cbuffer VertexArgs : register(b2) { uint2 arg1; };")
        d.ptr[name] = ("tile", "arg1", "0")
        d.bindings.append(["vertex-buffer", 1, "b2"])
    elif kind == "render_target" and d.output_type == MRT:
        n = int(re.search(r'"air.render_target", i32 (\d+),', desc)[1])
        require(n in (0, 1, 2), "bad attachment")
        typ = "float" if n == 2 else "float4"
        require(('!"float"' if n == 2 else '!"half4"') in desc, "attachment type")
        d.decl.append(f"Texture2D<{typ}> prior{n} : register(t{1 + n});")
        d.bindings.append(["previous-pass-color", n, f"t{1 + n}"])
        d.emit(name, typ, f"prior{n}.Load(int3(int2(pos.xy),0))")
    elif kind == "texture" and d.stage == "kernel" and '"air.location_index", i32 0,' in desc:
        if '!"texture2d<float, write>"' in desc:
            d.write_texture = name
            d.decl.append("RWTexture2D<float4> outputTex : register(u2);")
            d.bindings.append(["texture-write", 0, "u2"])
        elif '!"texture2d<float, read>"' in desc or '!"texture2d<float, sample>"' in desc:
            d.texture_decl(name, "texture-read")
        else:
            raise Refusal("unknown compute texture")
    elif kind == "indirect_buffer" and d.stage == "kernel" and '"air.location_index", i32 0,' in desc:
        require('!"air.buffer_size", i32 16' in desc, "argument buffer size")
        d.indirect = name
        d.threads = (1, 1, 1)
        d.decl += [
            "Texture2D<float4> image0 : register(t1);",
            "RWTexture2D<float4> outputTex : register(u2);",
        ]
        d.bindings += [["argument-buffer[0].read", 0, "t1"], ["argument-buffer[0].write", 1, "u2"]]
    elif (
        kind == "buffer"
        and d.stage == "kernel"
        and '"air.read_write"' in desc
        and ('!"uchar"' in desc or '!"float4"' in desc)
    ):
        slot = int(re.search(r'"air.location_index", i32 (\d+)', desc)[1])
        require(slot in (0, 1), "output buffer index")
        d.decl.append("RWByteAddressBuffer outputBytes : register(u1);")
        d.ptr[name] = ("byte" if '!"uchar"' in desc else "float4", "outputBytes", "0")
        d.bindings.append(["buffer", slot, "u1"])
    else:
        return False
    return True


def call(d, key, fn, args):
    if fn == "convert.f.v4f16.f.v4f32":
        d.emit(key, "float4", "f16tof32(f32tof16(" + d.typed(args[0]) + "))")
    elif fn == "convert.f.f32.s.i32":
        d.emit(key, "float", "float(asint(" + d.typed(args[0]) + "))")
    elif fn == "convert.u.i8.f.f32":
        d.emit(key, "uint", "uint(" + d.typed(args[0]) + ") & 255u")
    elif fn == "write_texture_2d.v4f32":
        require(
            d.write_texture
            and args[0].endswith(" " + d.write_texture)
            and args[3:] == ["i32 0", "i32 2"],
            "texture write",
        )
        d.body.append("outputTex[" + d.typed(args[1]) + "] = " + d.typed(args[2]) + ";")
    elif fn == "sample_texture_2d.v4f32":
        require(
            args[0].endswith(" " + d.texture)
            and args[3:]
            == [
                "i1 true",
                "<2 x i32> zeroinitializer",
                "i1 false",
                "float 0.000000e+00",
                "float 0.000000e+00",
                "i32 0",
            ],
            "sample parameters",
        )
        code = d.sampler_states[args[1].split()[-1]]
        require(code in SAMPLERS, "unrecognized constant sampler")
        label, n = SAMPLERS[code]
        sampler = f"SamplerState sampler{n} : register(s{n});"
        if sampler not in d.decl:
            d.decl.append(sampler)
            d.bindings.append(["clamp-" + label, 0, f"s{n}"])
        d.emit(key, "float4", f"image0.SampleLevel(sampler{n}, " + d.typed(args[2]) + ",0)")
    else:
        return False
    return True


def instruction(d, key, line, split):
    if m := re.fullmatch(r"alloca \[(\d+) x <2 x float>\], align 8", line):
        n = int(m[1])
        require(1 <= n <= 64, "stack array length")
        arr = "local" + str(len(d.arrays))
        d.arrays[key] = arr
        d.arrays_local.add(arr)
        d.body.append(f"float2 {arr}[{n}];")
    elif re.fullmatch(r"call void @llvm\.lifetime\.(?:start|end)\.p0\(.+\) #\d+", line):
        pass
    elif m := re.fullmatch(r"bitcast ptr (%[\w.]+) to ptr", line):
        require(m[1] in d.arrays, "only local identity bitcasts")
    elif line.startswith("store <2 x float> "):
        a = split(line[6:])
        kind, base, offset = d.ptr[a[1].split()[-1]]
        require(kind == "array" and base in d.arrays_local, "store to constant array")
        d.body.append(f"{base}[{offset}] = {d.typed(a[0])};")
    elif line.startswith("getelementptr inbounds %struct.") and d.indirect:
        a = split(line)
        require(
            a[1].split()[-1] == d.indirect
            and a[2:] in (["i64 0", "i32 0", "i32 0"], ["i64 0", "i32 1", "i32 0"]),
            "texture pair GEP",
        )
        d.ptr[key] = ("texture-pair", int(a[3][-1]), "0")
    elif line.startswith("load ptr addrspace(1)") and d.indirect:
        kind, which, _ = d.ptr[split(line)[1].split()[-1]]
        require(kind == "texture-pair", "argument indirection")
        if which == 0:
            d.texture = key
        else:
            d.write_texture = key
    elif line.startswith("store <4 x float> "):
        a = split(line[6:])
        kind, base, index = d.ptr[a[1].split()[-1]]
        require(kind == "float4", "float4 write")
        d.body.append(f"{base}.Store4(16u * {index},asuint({d.typed(a[0])}));")
    elif line.startswith("store i8 "):
        a = split(line[6:])
        kind, base, index = d.ptr[a[1].split()[-1]]
        require(kind == "byte", "byte write")
        val = d.expr(a[0].removeprefix("i8 "), "uint")
        # Only disjoint byte stores. Do not widen a byte store to a racy DWORD RMW.
        d.body.append(f"{base}.InterlockedAnd({index} & ~3u, ~(255u << (({index} & 3u)*8u)));")
        d.body.append(f"{base}.InterlockedOr({index} & ~3u, ({val} & 255u) << (({index} & 3u)*8u));")
    elif line.startswith("fptrunc float ") and line.endswith(" to half"):
        d.emit(key, "float", "f16tof32(f32tof16(" + d.typed(line[8:-8]) + "))")
    elif line.startswith(("insertvalue " + MRT, "insertvalue " + VARYING)):
        layout = d.output_type
        fields = OUTPUTS[layout]
        src, new, idx = split(line[len("insertvalue ") + len(layout) + 1 :])
        if src == "undef":
            values = [None] * len(fields)
        elif src.startswith("<{") and src.endswith("}>"):
            values = [None if v.endswith(" undef") else d.typed(v) for v in split(src[2:-2])]
        else:
            values = d.aggregate[src].copy()
        index = int(idx)
        require(0 <= index < len(fields) and len(values) == len(fields), "invalid insertion")
        values[index] = d.typed(new)
        d.aggregate[key] = values
    elif d.output_type and line.startswith("ret " + d.output_type + " "):
        values = d.aggregate[line.split()[-1]]
        require(None not in values, "undefined output")
        d.body.append("Output o;")
        d.body += [f"o.field{i} = {v};" for i, v in enumerate(values)] + ["return o;"]
        d.ret = True
    else:
        return False
    return True
