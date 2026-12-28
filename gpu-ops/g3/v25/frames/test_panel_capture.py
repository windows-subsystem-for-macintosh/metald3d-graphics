#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline tests. HTTP responses are in memory. No guest UI or screen assets."""
import http.client
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

import panel_capture as pc


def fixture(*, base=70, bar=True, cursor=None, size=(1280, 800), quality=82):
    # Abstract color blocks exercise JPEG encoding. They have no UI content.
    image = Image.new("RGB", size, (base,) * 3)
    if bar:
        image.paste((210, 210, 210), (100, 190, 620, 230))
    if cursor:
        x, y = cursor
        image.paste((250, 250, 250), (x, y, x + 30, y + 30))
    data = io.BytesIO()
    image.save(data, format="JPEG", quality=quality)
    return data.getvalue()


A = fixture()
B = fixture(base=130)


class Wire:
    def __init__(self, data):
        self.data = data

    def makefile(self, mode):
        return io.BytesIO(self.data)


class CaptureTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent)
        self.addCleanup(directory.cleanup)
        self.out = Path(directory.name) / "capture"
        self.cap = pc.PanelCapture(self.out, port=8080)
        self.responses = []
        connect = patch.object(http.client, "HTTPConnection")
        self.client = connect.start()
        self.addCleanup(connect.stop)
        self.client.return_value.getresponse.side_effect = self.reply

    def tearDown(self):
        self.assertEqual([path for path, wire in self.responses], [])

    def reply(self):
        self.client.assert_called_with("127.0.0.1", 8080, timeout=2)
        path, wire = self.responses.pop(0)
        self.client.return_value.request.assert_called_with(
            "GET", path, headers={"Connection": "close"})
        r = http.client.HTTPResponse(Wire(wire))
        r.begin()
        return r

    def enqueue(self, path, mime, body, extra="", status="200 OK"):
        head = (f"HTTP/1.1 {status}\r\nContent-Type: {mime}\r\n"
                f"Content-Length: {len(body)}\r\n{extra}\r\n").encode()
        self.responses.append((path, head + body))

    def status(self, n, **kwargs):
        s = dict(connected=True, power=True, width=1280, height=800, frames=n)
        s.update(kwargs)
        self.enqueue("/api/status", "application/json", json.dumps(s).encode())

    def frame(self, n, jpg, after=None, header=None, **kwargs):
        self.status(n)
        extra = "" if header is None else f"X-WSM-Frame: {header}\r\n"
        self.enqueue("/frame.jpg", "image/jpeg", jpg, extra)
        self.status(n if after is None else after, **kwargs)
        return self.cap.poll()["result"]

    def test_stock_pair_and_metadata(self):
        self.assertEqual(self.frame(1, A), "candidate")
        self.assertEqual(self.frame(3, B), "candidate_pair")
        result = self.cap.finish()
        self.assertTrue(result["candidate_pair"] and result["review_required"])
        self.assertEqual(result["auto_login_report"], "gate.json")
        self.assertEqual(result["pair"]["b"]["frame"], 3)
        self.assertEqual(result["panel_size"], [1280, 800])
        self.assertEqual(result["jpeg_size"], [1280, 800])
        self.assertEqual((self.out / "first.jpg").read_bytes(), A)
        self.assertEqual((self.out / "a.jpg").read_bytes(), A)
        self.assertEqual((self.out / "b.jpg").read_bytes(), B)
        self.assertTrue(pc.verify_pair(self.out))
        (self.out / "a.jpg").write_bytes(B)
        self.assertFalse(pc.verify_pair(self.out))
        with self.assertRaises(RuntimeError):
            self.cap.poll()
        with self.assertRaises(FileExistsError):
            pc.PanelCapture(self.out)

    def test_header_allows_moving_counter_inside_interval(self):
        self.assertEqual(self.frame(11, A, after=13, header=12), "candidate")
        self.assertEqual(self.frame(13, B, after=15, header=15), "candidate_pair")
        summary = self.cap.finish()
        self.assertEqual(summary["pair"]["a"]["header_frame"], 12)
        self.assertEqual(summary["pair"]["a"]["frame"], 12)
        self.assertTrue(pc.verify_pair(self.out))

    def test_preserve_press_pair_across_later_animation(self):
        for n, img, mark in [(1, A, [0,0]), (2, B, [1,1]), (3, A, [1,1])]:
            self.status(n, wsm_down=mark)
            self.enqueue("/frame.jpg", "image/jpeg", img)
            self.status(n, wsm_down=mark)
            self.cap.poll()
        pair = self.cap.finish()["pair"]
        self.assertTrue(pair["brackets_press"])
        self.assertEqual(pair["b"]["frame"], 2)
        self.assertTrue(pc.verify_pair(self.out))
        for invalid in ([2,1], [1,2], [1,0], [0,1]):
            b = dict(pair["b"], panel={"wsm_down": invalid})
            self.assertFalse(pc.brackets_press(pair["a"], b))

    def test_inconsistent_snapshot(self):
        self.assertEqual(self.frame(2, A, after=3), "unstable_snapshot")
        self.assertEqual(self.frame(4, A, after=5, header=3), "frame_out_of_range")
        self.assertEqual(self.frame(6, A, after=7, header=8), "frame_out_of_range")
        self.assertEqual(self.frame(8, A, after=9, header=8, power=False), "unstable_snapshot")
        self.assertEqual(self.frame(10, A, after=9, header=9), "unstable_snapshot")
        self.assertIsNone(self.cap.finish()["first_decoded"])

    def test_ignored_blank_noise_cursor_and_duplicates(self):
        for n, base in enumerate((0, 5, 112, 255), 1):
            self.assertEqual(self.frame(n, fixture(base=base, bar=False)), "blank_or_low_contrast")
        self.assertFalse((self.out / "first.jpg").exists())
        self.assertEqual(self.frame(5, fixture(cursor=(35, 25))), "candidate")
        self.status(5)
        self.assertEqual(self.cap.poll()["result"], "no_new_frame")
        self.assertEqual(self.frame(6, fixture(cursor=(35, 25))), "duplicate_or_noise")
        self.assertEqual(self.frame(7, fixture(cursor=(35, 25), quality=85)), "duplicate_or_noise")
        self.assertEqual(self.frame(8, fixture(cursor=(630, 359))), "cursor_sized")
        self.assertEqual(self.frame(9, fixture(cursor=(370, 25))), "cursor_sized")
        result = self.cap.finish()
        self.assertEqual(result["first_decoded"]["frame"], 1)
        self.assertEqual(result["first"]["frame"], 5)
        self.assertFalse(result["candidate_pair"])
        self.assertFalse(pc.verify_pair(self.out))

    def test_reconnect_and_counter_reset(self):
        self.assertEqual(self.frame(3, A), "candidate")
        self.status(3, connected=False)
        self.assertEqual(self.cap.poll()["result"], "waiting")
        self.status(3)
        self.assertEqual(self.cap.poll()["result"], "no_new_frame")
        self.assertEqual(self.frame(4, B), "candidate")
        self.status(1)
        self.assertEqual(self.cap.poll()["result"], "counter_reset")
        self.assertEqual(self.frame(2, A), "candidate")
        self.assertFalse(self.cap.finish()["candidate_pair"])

    def test_wrong_size_or_corrupt(self):
        self.status(0, width=0, height=0)
        self.assertEqual(self.cap.poll()["result"], "waiting")
        self.status(1, width=720, height=450)
        self.assertEqual(self.cap.poll()["result"], "wrong_panel_size")
        self.assertEqual(self.frame(2, fixture(size=(640, 400))), "invalid_jpeg")
        self.assertEqual(self.frame(3, A[:30] + A[-2:]), "invalid_jpeg")
        self.assertEqual(self.frame(4, A[:-1]), "invalid_jpeg")
        self.assertFalse(self.cap.finish()["first_jpeg"])

    def test_redirect_invalid_header_and_payload(self):
        self.enqueue("/api/status", "application/json", b"x", "Location: /other\r\n", "302 Found")
        self.assertEqual(self.cap.poll()["result"], "panel_error")
        self.status(True)
        self.assertEqual(self.cap.poll()["result"], "panel_error")
        for n, header in enumerate(("X-WSM-Frame: -5\r\n", "X-WSM-Frame: 6\r\nX-WSM-Frame: 6\r\n"), 5):
            self.status(n)
            self.enqueue("/frame.jpg", "image/jpeg", A, header)
            self.assertEqual(self.cap.poll()["result"], "panel_error")
        self.status(0, extra_field="not-for-archive")
        self.cap.poll()
        self.assertNotIn("not-for-archive", (self.out / "events.jsonl").read_text())
        self.assertFalse(self.cap.finish()["first_jpeg"])

    def test_last_pair_is_kept(self):
        self.frame(1, A)
        self.frame(2, B)
        self.frame(3, A)
        summary = self.cap.finish()
        pair = summary["pair"]
        self.assertEqual((pair["a"]["frame"], pair["b"]["frame"]), (2, 3))
        self.assertEqual(len(list(self.out.glob("*.jpg"))), 4)
        self.assertTrue(pc.verify_pair(self.out))

    def test_reference_panel_http_handler_offline(self):
        root = next((p for p in Path(__file__).resolve().parents
                     if (p / "ref/idroid-head/docker/web-panel.py").is_file()), None)
        if root is None:
            self.skipTest("reference tree absent")
        spec = importlib.util.spec_from_file_location(
            "wsm_reference_panel", root / "ref/idroid-head/docker/web-panel.py")
        panel = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(panel)
        bridge = panel.PanelBridge("127.0.0.1", 27042)
        bridge.connected, bridge.width, bridge.height = True, 1280, 800
        handler = panel.make_handler(bridge)

        class Request:
            def __init__(self, path):
                self.reply = bytearray()
                self.raw = f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n"

            def makefile(self, *args):
                return io.BytesIO(self.raw.encode())

            def sendall(self, wire):
                self.reply.extend(wire)

        for n, jpg in ((1, A), (2, B)):
            bridge.frames, bridge.jpeg = n, jpg
            for path in ("/api/status", "/frame.jpg", "/api/status"):
                req = Request(path)
                handler(req, ("127.0.0.1", 8080), None)
                self.responses.append((path, req.reply))
            self.assertEqual(self.cap.poll()["frame"], n)
        self.assertTrue(self.cap.finish()["candidate_pair"])
        self.assertTrue(pc.verify_pair(self.out))


if __name__ == "__main__":
    unittest.main()
