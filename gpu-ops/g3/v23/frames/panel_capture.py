#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Collect review candidates from a local WSM test panel. Normal one-shot sign-in only for the provisioned lab image.

Use only on the isolated lab copy; no host input or secrets.
Status reports original dimensions. v18 uses full resolution.
"""
import argparse
import collections
import datetime
import hashlib
import http.client
import io
import json
import math
import os
import sys
import time
from pathlib import Path

from PIL import Image, ImageChops


EXPECTED = (1280, 800)
JPEG_SIZE = EXPECTED
CURSOR = 64
DELTA = 24
MIN_PIXELS = 120


def _get(port, path):
    # Direct loopback GET only. Ignore proxy settings, cookies and redirects.
    mime, limit = {
        "/api/status": ("application/json", 4096),
        "/frame.jpg": ("image/jpeg", 2 << 20),
    }[path]
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
    try:
        conn.request("GET", path, headers={"Connection": "close"})
        with conn.getresponse() as response:
            if response.status != 200 or response.headers.get_content_type() != mime:
                raise ValueError("unexpected response")
            if response.length is None or not 0 < response.length <= limit:
                raise ValueError("unexpected response length")
            headers = response.headers.get_all("X-WSM-Frame", [])
            frame = None
            if headers:
                if (len(headers) != 1 or not headers[0].isascii()
                        or not headers[0].isdigit() or not 0 < len(headers[0]) <= 20):
                    raise ValueError("invalid frame header")
                frame = int(headers[0])
            return response.read(), frame
    except OSError as exc:
        # Keep filesystem failures in the caller separate from transport errors.
        raise ConnectionError("panel unavailable") from exc
    finally:
        conn.close()


def _status(port):
    data = json.loads(_get(port, "/api/status")[0])
    fields = ("connected", "power", "width", "height", "frames")
    if not isinstance(data, dict) or not all(type(data.get(k)) is bool for k in fields[:2]):
        raise ValueError("invalid panel state")
    if not all(type(data.get(k)) is int and data[k] >= 0 for k in fields[2:]):
        raise ValueError("invalid panel counter or size")
    status = {k: data[k] for k in fields}
    down = data.get("wsm_down")
    if isinstance(down, list) and len(down) == 2 and all(type(x) is int and x >= 0 for x in down):
        status["wsm_down"] = down
    return status


def brackets_press(a, b):
    before = a["panel_after"].get("wsm_down")
    after = b["panel"].get("wsm_down")
    return bool(before and after and a["epoch"] == b["epoch"] and
                after[0] == before[0] + 1 and a["frame"] <= after[1] < b["frame"] and
                0 <= b["elapsed_ms"] - a.get("last_seen_ms", a["elapsed_ms"]) <= 5000)


def _frame_number(before, after, header):
    """Diagnostic headers are sampled with the JPEG under bridge.lock.

    A stock web-panel.py has no sequence header. In that case both counters
    must match since the JPEG could be any frame in the closed interval.
    """
    for s in (before, after):
        if (s["connected"] is not True or s["power"] is not True
                or (s["width"], s["height"]) != EXPECTED
                or type(s["frames"]) is not int or s["frames"] < 1):
            return None
    lower, upper = before["frames"], after["frames"]
    if header is None:
        return lower if lower == upper else None
    return header if type(header) is int and lower <= header <= upper else None


def _decode(jpg):
    if not jpg.startswith(b"\xff\xd8\xff") or not jpg.endswith(b"\xff\xd9"):
        raise ValueError("invalid JPEG markers")
    with Image.open(io.BytesIO(jpg), formats=["JPEG"]) as im:
        # Check the declared size before allocating the pixel array.
        if im.size != JPEG_SIZE or im.mode != "RGB":
            raise ValueError("unexpected JPEG geometry or color mode")
        im.load()
        return im.copy()


def _visible(image):
    # Trim the extreme 0.5% at both ends to discount sparse compression noise.
    luma = image.convert("L")
    hist = luma.histogram()
    trim = sum(hist) // 200
    low, high = 0, 255
    while sum(hist[:low + 1]) <= trim:
        low += 1
    while sum(hist[high:]) <= trim:
        high -= 1
    if high < 24 or high - low < 16:
        return False
    box = luma.point([255 * (v >= 24) for v in range(256)]).getbbox()
    return bool(box and max(box[2] - box[0], box[3] - box[1]) > CURSOR)


def _cursor_only(mask):
    """Can all changed pixels fit into two small squares (old and new cursor)?

    In such a cover one square can be aligned to the left edge and one
    vertical extreme. If it covers neither extreme, the other covers both,
    so the whole height already fits. Try both placements on the mask.
    """
    x, y, right, bottom = mask.getbbox()
    if max(right - x, bottom - y) <= CURSOR:
        return True
    for top in (y, bottom - CURSOR):
        rest = mask.copy()
        rest.paste(0, (x, top, x + CURSOR, top + CURSOR))
        box = rest.getbbox()
        if not box or max(box[2] - box[0], box[3] - box[1]) <= CURSOR:
            return True
    return False


def _compare(a, b):
    r, g, blue = ImageChops.difference(a, b).split()
    peak = ImageChops.lighter(ImageChops.lighter(r, g), blue)
    mask = peak.point([255 * (v >= DELTA) for v in range(256)])
    pixels = mask.histogram()[255]
    reason = "changed"
    if pixels < MIN_PIXELS:
        reason = "duplicate_or_noise"
    elif _cursor_only(mask):
        reason = "cursor_sized"
    return {"change": reason, "pixels": pixels}


def _write(path, data):
    tmp = path.with_suffix(".tmp")
    with tmp.open("xb") as f:
        f.write(data)
    tmp.replace(path)


class PanelCapture:
    """Single-threaded polling helper. Use one new directory per boot."""

    def __init__(self, folder, port=8081):
        if type(port) is not int or not 1 <= port <= 65535:
            raise ValueError("invalid loopback port")
        self.folder, self.port = Path(folder), port
        self.folder.mkdir(mode=0o700, parents=True)
        self.start = time.monotonic()
        self.epoch = self.counter = self.processed = 0
        self.anchor = self.first = self.first_decoded = self.pair = None
        self.counts = collections.Counter()
        self.done = False

    def _reset(self, counter):
        self.epoch += 1
        self.anchor = None
        # A reconnect may expose the previous cached JPEG until the next swap.
        self.counter = self.processed = counter

    def _sample(self, e):
        s = e["panel"] = _status(self.port)
        n = s["frames"]
        if not s["connected"] or not s["power"] or n == 0:
            self._reset(n)
            return "waiting"
        if (s["width"], s["height"]) != EXPECTED:
            self._reset(n)
            return "wrong_panel_size"
        if n < self.counter:
            self._reset(n)
            return "counter_reset"
        self.counter = n
        if n == self.processed:
            if self.anchor and self.anchor[0]["frame"] == n and (
                    s.get("wsm_down") == self.anchor[0]["panel_after"].get("wsm_down")):
                self.anchor[0]["last_seen_ms"] = e["elapsed_ms"]
            return "no_new_frame"
        jpg, header = _get(self.port, "/frame.jpg")
        e["header_frame"] = header
        after = e["panel_after"] = _status(self.port)
        self.counter = after["frames"]
        if (self.counter < n or not after["connected"] or not after["power"]
                or (after["width"], after["height"]) != EXPECTED):
            self._reset(self.counter)
            return "unstable_snapshot"
        frame = _frame_number(s, after, header)
        if frame is None:
            return "unstable_snapshot" if header is None else "frame_out_of_range"
        try:
            image = _decode(jpg)
        except (ValueError, OSError, SyntaxError, Image.DecompressionBombError):
            return "invalid_jpeg"
        self.processed = frame
        _write(self.folder / "latest.jpg", jpg)
        e.update(sha256=hashlib.sha256(jpg).hexdigest(), jpeg_size=list(image.size),
                 frame=frame, epoch=self.epoch, length=len(jpg))
        record = e.copy()
        if self.first_decoded is None:
            self.first_decoded = record
        if not _visible(image):
            return "blank_or_low_contrast"
        if self.first is None:
            _write(self.folder / "first.jpg", jpg)
            self.first = record
        if self.anchor is not None:
            old, old_image, old_jpg = self.anchor
            e["compared_to"] = old["frame"]
            diff = _compare(old_image, image)
            e.update(diff)
            if diff["change"] != "changed":
                return diff["change"]
            press = brackets_press(old, record)
            if press or not self.pair or not self.pair["brackets_press"]:
                _write(self.folder / "a.jpg", old_jpg)
                _write(self.folder / "b.jpg", jpg)
                self.pair = {"a": old, "b": record, "difference": diff, "brackets_press": press}
        self.anchor = record, image, jpg
        return "candidate_pair" if "change" in e else "candidate"

    def poll(self):
        if self.done:
            raise RuntimeError("capture already closed")
        event = {"utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                 "elapsed_ms": int((time.monotonic() - self.start) * 1000)}
        try:
            result = self._sample(event)
        except (ConnectionError, TimeoutError, http.client.HTTPException, ValueError) as exc:
            # Never include the remote body or its error message in records.
            self._reset(self.counter)
            result = "panel_error"
            event["error"] = type(exc).__name__
        self.counts[result] += 1
        event.update(result=result, candidate_pair=self.pair is not None)
        with (self.folder / "events.jsonl").open("a", encoding="utf-8") as log:
            print(json.dumps(event), file=log)
        return event

    def finish(self):
        summary = {
            "source": f"http://127.0.0.1:{self.port}/frame.jpg",
            "panel_size": list(EXPECTED), "jpeg_size": list(JPEG_SIZE),
            "screening": {"delta": DELTA, "min_pixels": MIN_PIXELS, "cursor_side": CURSOR},
            "results": dict(self.counts), "first_decoded": self.first_decoded,
            "first_jpeg": self.first is not None, "first": self.first,
            "candidate_pair": self.pair is not None, "pair": self.pair,
            "review_required": True, "auto_login_report": "gate.json", "input_events": "hid.jsonl if attached",
        }
        if not self.done:
            _write(self.folder / "summary.json", (json.dumps(summary, indent=2) + "\n").encode())
            self.done = True
        return summary


def verify_pair(folder):
    """Offline integrity and screening check. Does not establish UI identity."""
    folder = Path(folder)
    summary = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
    if not summary["candidate_pair"]:
        return False
    pair = summary["pair"]
    a, b = pair["a"], pair["b"]
    if pair.get("brackets_press", False) != brackets_press(a, b):
        return False
    if a["epoch"] != b["epoch"] or not 0 < a["frame"] < b["frame"]:
        return False
    images = []
    for name, r in (("a.jpg", a), ("b.jpg", b)):
        if _frame_number(r["panel"], r["panel_after"], r["header_frame"]) != r["frame"]:
            return False
        data = (folder / name).read_bytes()
        if len(data) != r["length"] or hashlib.sha256(data).hexdigest() != r["sha256"]:
            return False
        im = _decode(data)
        if list(im.size) != r["jpeg_size"] or not _visible(im):
            return False
        images.append(im)
    diff = _compare(*images)
    return diff["change"] == "changed" and diff == pair["difference"]


def process_sample(folder,elapsed):
    names={'loginwindow','WindowServer','Dock','Finder','SystemUIServer','SecurityAgent','loginitemsd',
           'UserEventAgent','launchservicesd','cfprefsd','runningboardd','authd','trustd','tccd','gpu-host',
           'TextEdit','backgroundtaskm','lsd','System Settings','CoreServicesUIA','Setup Assistant','WallpaperAgent'}
    procs={}
    for d in Path('/proc').glob('[0-9]*'):
        try:
            name=(d/'comm').read_text().strip()
            if name in names:
                procs.setdefault(name,[]).append(int(d.name))
        except OSError:
            continue
    with (folder/'process.jsonl').open('a') as f:
        print(json.dumps({'elapsed_ms':elapsed,'procs':procs}),file=f)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="new private directory, or existing with --verify")
    parser.add_argument("--port", type=int, default=8081)
    parser.add_argument("--seconds", type=float, default=160)
    parser.add_argument("--interval", type=float, default=0.5)
    parser.add_argument("--verify", action="store_true", help="offline check of the candidate pair")
    args = parser.parse_args()
    if args.verify:
        valid = verify_pair(args.folder)
        print(json.dumps({"pair_rechecked": valid, "review_required": True}))
        return 0 if valid else 2
    if not all(math.isfinite(x) and x > 0 for x in (args.seconds, args.interval)):
        parser.error("seconds and interval must be finite and positive")
    cap = PanelCapture(args.folder, args.port)
    deadline = cap.start + args.seconds
    sys.path.insert(0,'/opt/wsm')
    from autologin import Gate
    gate=Gate(args.folder,sys.stdin.buffer.read(7))
    next_proc = 0
    try:
        while time.monotonic() < deadline:
            ev=cap.poll()
            gate.observe(ev)
            if ev['elapsed_ms']>=next_proc:
                process_sample(args.folder,ev['elapsed_ms'])
                next_proc=ev['elapsed_ms']+5000
            if (args.folder/'finish').exists(): break
            time.sleep(max(0, min(args.interval, deadline - time.monotonic())))
    finally:
        result = cap.finish()
    print(json.dumps(result))
    return 0 if result["candidate_pair"] else 2


if __name__ == "__main__":
    os.umask(0o077)
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, TypeError) as exc:
        sys.exit(f"Capture error: {type(exc).__name__}")
