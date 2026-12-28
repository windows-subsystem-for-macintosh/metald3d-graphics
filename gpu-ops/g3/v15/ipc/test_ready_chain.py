# SPDX-License-Identifier: GPL-3.0-or-later
import json
import unittest
from ready_chain import analyze


def event(n, event_type, rest="", tid=441):
    return f"v15-ipc {event_type} n={n} pid=71 task=25 tid={tid} {rest}".rstrip()


def note(n, stage, binding="id=901 gen=7", cookie=4294967299, tid=441):
    return event(n, "knote", f"stage={stage} name=4355 cookie={cookie} {binding} kq=1 wl=17 "
                 f"enabled=1 busy={int(stage == 1)} active=1 listed=1 serving=1 thread=263 requested=0 owner=0", tid)


def boot():
    return [
        event(1, "thread", "thread=263", tid=555),
        event(2, "service", "wl=17 thread=263 events=1 returning=0", tid=555),
        event(3, "pop", "rseq=24 id=84 gen=2 from=66 q=0"),
        event(4, "desc", "rseq=24 via=84 vgen=2 from=66 id=901 gen=7 name=4355"),
        event(5, "out", "rseq=24 err=0"),
        "2026-12-26T11:27:21.298123Z ipc-send seq 14 tid 345 pid 66 proc tccd msg 37 size 64 "
        "-> name 0x203 id 901 gen 7 right 17 recv-task 25 recv-pid 71 q 1 nsets 0",
        event(6, "hook", "id=901 gen=7 name=4355 cookie=4294967299 set=0 q=1 ready=1"),
        note(7, 1, "id=0 gen=0"),
        note(8, 2),
        note(9, 3),
    ]


def first_hook(log):
    return analyze(log)["trustd"][0]["ports"][0]["hooks"][0]


class ReadyChain(unittest.TestCase):
    def test_synchronous_ready_before_watch_key(self):
        r = analyze(boot())
        self.assertFalse(r["capture_warning"])
        h = first_hook(boot())
        self.assertTrue(h["backlog_at_install"])
        self.assertEqual(h["transfer_lines"], [4])
        self.assertEqual(h["prior_sends"], [6])
        self.assertEqual(h["ready"][0]["id"], 0)
        self.assertEqual(h["active_with_servicer"][0]["servicer_tid"], 555)
        self.assertEqual(h["last_service"]["line"], 2)
        self.assertFalse(h["delivery"])

    def test_delivery_and_copyout_separate(self):
        log = boot() + [
            note(10, 4, tid=555),
            event(11, "pop", "rseq=25 id=901 gen=7 from=66 q=0", 555),
            event(12, "out", "rseq=25 err=0", 555),
            event(13, "deliver", "wl=17 thread=263 name=4355 cookie=4294967299 err=0", 555),
        ]
        p = analyze(log)["trustd"][0]["ports"][0]
        self.assertEqual(p["dequeues"][0]["out"]["err"], 0)
        self.assertEqual(len(p["hooks"][0]["collect"]), 1)
        self.assertEqual(p["hooks"][0]["delivery"][0]["err"], 0)
        self.assertFalse(first_hook(log[:-1])["delivery"])

    def test_failed_descriptor_copyout(self):
        log = boot()
        log[4] = event(5, "out", "rseq=24 err=88")
        self.assertFalse(first_hook(log)["transfer_lines"])

    def test_wrong_task_or_recycled_cookie_or_port(self):
        log = boot()
        log[7] = note(7, 1, cookie=8589934595)
        self.assertFalse(first_hook(log)["ready"])
        log[7] = note(7, 1, binding="id=901 gen=4")
        self.assertFalse(first_hook(log)["ready"])
        log[7] = note(7, 1).replace("task=25", "task=26")
        self.assertFalse(first_hook(log)["ready"])
        log[5] = log[5].replace("gen 7", "gen 8")
        self.assertFalse(analyze(log)["trustd"][0]["ports"][0]["hooks"])

    def test_transit_requires_known_client(self):
        log = boot()
        log[5] = log[5].replace("recv-task 25 recv-pid 71", "recv-task -1 recv-pid -1")
        self.assertEqual(first_hook(log)["transfer_lines"], [4])
        log[5] = log[5].replace("pid 66", "pid 99")
        self.assertFalse(analyze(log)["trustd"][0]["ports"])

    def test_incomplete_or_combined_log(self):
        self.assertTrue(analyze(boot()[1:])["capture_warning"])
        self.assertTrue(analyze(boot() + [event(10, "limit")])["capture_warning"])
        duplicate = analyze(boot() * 2)
        self.assertTrue(duplicate["trustd"][0]["ambiguous"])
        self.assertFalse(duplicate["trustd"][0]["ports"])
        r = analyze(boot() + ["v15-ipc desc n=10 value=do_not_copy", "strings: do_not_copy"])
        self.assertTrue(r["capture_warning"])
        self.assertNotIn("do_not_copy", json.dumps(r))

    def test_reordered_rows_and_conflicting_name(self):
        log = boot()
        log[-3], log[-2] = log[-2], log[-3]
        self.assertEqual(len(first_hook(log)["ready"]), 1)
        log[-3] = log[-3].replace("name=4355", "name=4359")
        self.assertFalse(first_hook(log)["bind"])
        self.assertFalse(first_hook(log)["ready"])

    def test_missing_thread_mapping(self):
        log = boot()
        log[0] = event(1, "thread", "thread=267")
        self.assertNotIn("servicer_tid", first_hook(log)["active_with_servicer"][0])


if __name__ == "__main__":
    unittest.main()
