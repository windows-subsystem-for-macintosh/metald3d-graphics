# SPDX-License-Identifier: GPL-3.0-or-later
"""Resolve the AIR entry's argument list; nested argument metadata is not a top-level binding."""

import re

from .container import require


def arguments(ir, stage, name):
    nodes = dict(re.findall(r"^(!\d+) = !\{(.*)\}$", ir, re.MULTILINE))
    roots = re.findall(r"^!air\.(kernel|vertex|fragment) = !\{(!\d+)\}$", ir, re.MULTILINE)
    require(len(roots) == 1 and roots[0][0] == stage, "stage mismatch")
    entry = nodes[roots[0][1]]
    ref = re.fullmatch(r"ptr @" + re.escape(name) + r", (!\d+), (!\d+)", entry)
    require(ref, "missing entry metadata")
    ids = nodes[ref[2]].split(", ") if nodes[ref[2]] else []
    result = []
    for i, node in enumerate(ids):
        raw = nodes[node]
        match = re.match("i32 " + str(i) + r', !"air\.(\w+)"', raw)
        require(match, "invalid AIR argument metadata")
        if match[1] == "indirect_buffer":
            layout = nodes[re.search(r'"air.struct_type_info", (!\d+)', raw)[1]]
            members = re.findall(
                r'i32 (\d+), i32 8, i32 0, !"texture2d<float, (sample|write)>", !"[^"]+", !"air.indirect_argument", (!\d+)',
                layout,
            )
            require(
                len(members) == 2
                and [(m[0], m[1]) for m in members] == [("0", "sample"), ("8", "write")],
                "unknown argument buffer",
            )
            for j, member in enumerate(members):
                require(
                    f'!"air.location_index", i32 {j}, i32 1' in nodes[member[2]],
                    "unknown argument slot",
                )
        result.append((match[1], raw))
    return result
