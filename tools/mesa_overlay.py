#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Apply the MetalD3D queue-side bridge to a separate, verified Mesa 25.2.8 source tree."""

import argparse
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parents[1] / "runtime/wsm"
HASHES = {
    "lvp_device.c": "643e4f421ddd03a100b88bac7038d4713cabef0b1be49637c2a7414a8b52fde8",
    "lvp_execute.c": "93f23d61d13097f9a6a0c9ea39049bcff207d6d10ec3fdcacad3064e32e49c54",
    "lvp_pipeline.c": "67427ba594f80cc78c99d8440d87318accf0966c3e1bf32e5c0b099e9729acd8",
    "lvp_private.h": "72be2e4e4337de4f64022512b765544aa332dcbf45ec4bf4c2014098c2dc57f3",
}


def once(text, old, new, n=1):
    if text.count(old) != n:
        raise ValueError("incompatible Mesa context: " + old)
    return text.replace(old, new)


def overlay(root):
    lvp = root / "src/gallium/frontends/lavapipe"
    original = {}
    for name, h in HASHES.items():
        p = lvp / name
        backup = lvp / (name + ".upstream")
        raw = (backup if backup.exists() else p).read_bytes()
        if hashlib.sha256(raw).hexdigest() != h:
            raise ValueError("Mesa 25.2.8 expected: " + name)
        if not backup.exists():
            backup.write_bytes(raw)
        original[name] = raw.decode()
    new = {}
    # Mesa links wsi_common_headless on all non-Windows targets. Initialize its WSI
    # device here as well, even when no physical display server is installed.
    new["lvp_device.c"] = once(
        original["lvp_device.c"],
        "#if defined(VK_USE_PLATFORM_WAYLAND_KHR) ||",
        "#if defined(VK_EXT_headless_surface) || defined(VK_USE_PLATFORM_WAYLAND_KHR) ||",
    )
    new["lvp_private.h"] = once(
        original["lvp_private.h"],
        "struct lvp_pipeline_nir {",
        "struct lvp_pipeline_nir {\n   char md_key[65];",
    )
    text = once(
        original["lvp_pipeline.c"],
        "struct lvp_pipeline_nir *\nlvp_create_pipeline_nir(nir_shader *nir)",
        '#include "md_key.inc"\nstruct lvp_pipeline_nir *\nlvp_create_pipeline_nir(nir_shader *nir)',
    )
    new["lvp_pipeline.c"] = once(
        text,
        "   pipeline_nir->nir = nir;",
        "   pipeline_nir->nir = nir;\n   md_shader_ready(pipeline_nir);",
    )
    text = original["lvp_execute.c"]
    anchor = "static void handle_draw(struct vk_cmd_queue_entry *cmd,"
    text = once(text, anchor, '#include "md_draw.inc"\n' + anchor)
    call = "   state->pctx->draw_vbo(state->pctx, &state->info, 0, NULL, &draw, 1);"
    large, indirect = text.split("static void handle_draw_indirect(", 1)
    text = (
        once(large, call, "   if (md_draw(state, &draw)) return;\n" + call + "\n   md_after(state);", 2)
        + "static void handle_draw_indirect("
        + indirect
    )
    point = "   lvp_execute_cmd_buffer(&cmd_buffer->vk.cmd_queue.cmds, state, device->print_cmds);"
    text = once(text, point, "   md_begin_buffer();\n" + point + "\n   md_event(MD_END);")
    point = "   LIST_FOR_EACH_ENTRY(cmd, cmds, cmd_link) {"
    text = once(text, point, point + "\n      md_before(state,cmd);")
    new["lvp_execute.c"] = text
    for name, data in new.items():
        p = lvp / name
        if p.read_text() != data:
            p.write_text(data)
    for p in HERE.iterdir():
        if p.suffix in [".inc", ".h"]:
            dst = lvp / p.name
            if not dst.exists() or dst.read_bytes() != p.read_bytes():
                dst.write_bytes(p.read_bytes())


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("scratch_source", type=Path)
    overlay(ap.parse_args().scratch_source)
