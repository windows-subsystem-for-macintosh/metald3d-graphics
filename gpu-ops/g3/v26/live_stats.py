#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only interval counters from the current loopback WSM panel. No login or control."""
import http.client
import json
import sys
import time

METRICS = ("opportunities", "taken", "software", "memo", "dynamic", "checks", "submits", "ticks")


def read():
    # Deliberately no proxies, redirects, cookies, guest input or remote address option.
    client = http.client.HTTPConnection("127.0.0.1", 18081, timeout=3)
    try:
        client.request("GET", "/api/status", headers={"Cache-Control": "no-store"})
        reply = client.getresponse()
        if reply.status != 200:
            raise ValueError(f"status {reply.status}")
        data = reply.read(8193)
        if not 0 < len(data) <= 8192:
            raise ValueError("bad response size")
        return json.loads(data)
    finally:
        client.close()


def snapshot(status):
    if not isinstance(status, dict) or not status.get("connected") or not status.get("power"):
        return None
    m = status.get("metal")
    if m is None:
        return None
    if not isinstance(m, dict) or m.get("mode") not in ("adaptive", "active", "verify"):
        raise ValueError("unknown backend")
    x = dict(m, frames=status.get("frames"))
    x.setdefault("memo", 0)
    fields = (*METRICS, "revision", "frequency", "frames", "errors")
    if not all(type(x.get(k)) is int and 0 <= x[k] < 1 << 63 for k in fields):
        raise ValueError("invalid counter")
    if x["errors"] or not x["frequency"] or x["dynamic"] > x["taken"]:
        raise ValueError("invalid renderer state")
    if x["taken"] + x["memo"] + x["software"] != x["opportunities"]:
        raise ValueError("draw accounting mismatch")
    if x["taken"] and (not x["ticks"] or not x["submits"] or x["mode"] == "verify"):
        raise ValueError("unconfirmed hardware retirement")
    return x


def interval(a, b):
    if not a or not b or any(a[k] != b[k] for k in ("mode", "revision", "frequency")):
        return None
    changed = {k: b[k] - a[k] for k in (*METRICS, "frames")}
    if min(changed.values()) < 0 or changed["dynamic"] > changed["taken"]:
        return None
    changed["gpu_ms"] = changed["ticks"] * 1000 / b["frequency"]
    return changed


def main(samples=15):
    print("Local WSM / MetalD3D: interval counts, not system GPU utilisation.")
    print("sec     draws    GPU   dynamic    memo      CPU    tests  submits  GPU-ms panel-frames")
    previous = None
    last = None
    count = 0
    try:
        for i in range(samples + 1):
            if i:
                time.sleep(1)
            current = snapshot(read())
            now = time.monotonic()
            delta = interval(previous, current)
            if delta is None:
                if current:
                    print(f"{current['mode']} / revision {current['revision']} / total hardware draws: {current['taken']}", flush=True)
                else:
                    print("No active MetalD3D counters (boot, reference, or unavailable).", flush=True)
            else:
                print(f"{now-last:4.2f} {delta['opportunities']:8d} {delta['taken']:6d} {delta['dynamic']:9d} "
                      f"{delta['memo']:7d} {delta['software']:8d} {delta['checks']:8d} {delta['submits']:8d} "
                      f"{delta['gpu_ms']:7.2f} {delta['frames']:12d}", flush=True)
                count += 1
            previous, last = current, now
    except KeyboardInterrupt:
        return 130
    except (OSError, ValueError, http.client.HTTPException) as exc:
        print(f"Monitor only: {exc}. Keep WSM-MetalD3D.cmd open in a separate terminal.", file=sys.stderr)
        return 1
    print("dynamic is part of GPU. memo is not new GPU work. panel-frames are not viewer FPS.")
    return 0 if count else 2
