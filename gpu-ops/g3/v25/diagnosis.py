# SPDX-License-Identifier: GPL-3.0-or-later
"""Select only typed reports and counters from the foreground Docker stream."""
import collections
import datetime
import json
import re
import threading

from fs import fs15
from ipc import ready_chain

NUM = r"(?:0x[0-9a-f]{1,16}|\d{1,20})"
SEND = re.compile(r"ipc-send seq \d+ tid \d+ pid \d+ proc (?:WindowServer|loginwindow|tccd|trustd) "
                  r"msg \d+ size \d+ -> name "+NUM+r" id \d+ gen \d+ right \d+ recv-task -?\d+ recv-pid -?\d+ q \d+ nsets \d+")
LOGIN = re.compile(r"login15 (begin|end) pid=(\d+) tid=(\d+) n=(\d+)(?: kr=(\d+))?")
IO = re.compile(r"ipc-iokit-call seq \d+ tid \d+ pid \d+ proc WindowServer kind \d+ mig \d+ sel (\d+) "
                r"class (IOMobileFramebufferShim|IOSurfaceRoot) type \d+ node \d+ event-port [01] gpu-client [01]")
DUMP = re.compile(r"ikernel: thread (\d+) \((?:\S*/)?(loginwindow|WindowServer|tccd|trustd) pid (\d+)\): "
                  r"((?:running|in a call) pc "+NUM+r" lr "+NUM+r" x16 -?\d+ x0 "+NUM+r" x1 "+NUM+r" x2 "+NUM+r"|not in guest code)")
FRAME = re.compile(r"frame +\d+ "+NUM)
SWAP = re.compile(r"frame info: swap (\d+) (given with timestamps|on the glass) ")
TIMESTAMP = re.compile(r"^\d{4}-\d\d-\d\dT[\d:.]+Z\s+")


def save(p, obj):
    p.write_text(json.dumps(obj, indent=2) + "\n", encoding='utf8')


class Collector:
    def __init__(self):
        self.early = threading.Event()
        self.pids = set()
        self.stats = collections.Counter()
        self.failed = None

    def select(self, line):
        if line.startswith("gpu-host: "):
            if re.fullmatch(r"gpu-host: surfaces: (copied|in place, cached) \(surface RAM \d+ MiB, linear textures' rows aligned to \d+ bytes\)",line):
                return line
            if re.fullmatch(r"gpu-host: surface \d+: the device's copy was not written to its pages \(status \d+\)",line):
                return line
            if line.startswith('gpu-host: surface ') and 'a CPU lock goes on' in line:
                self.stats['long_surface_lock'] += 1
        # No catch-all pass-through, even when logging options change.
        if re.fullmatch(r"lock16 (?:[a-z]+=-?[0-9]+ ){11}err=-?[0-9]+", line): return line
        if line.startswith("v15-ipc "):
            try:
                e = ready_chain.parse_event(line, 0)
                self.pids.add(e['pid'])
                return line
            except (ValueError, KeyError):
                self.stats['invalid_ipc'] += 1
        elif line.startswith("fs15"):
            if fs15.EVENT.fullmatch(line.encode()) or fs15.CUT.fullmatch(line.encode()):
                return line
            self.stats['invalid_fs'] += 1
        elif line.startswith("ipc-send "):
            m = ready_chain.SEND.fullmatch(line)
            if m and int(m[7]) in self.pids and int(m[3]) >= 256:
                self.early.set()  # scheduling hint only, not a join condition
            if SEND.fullmatch(line):
                return line
        elif LOGIN.fullmatch(line) or IO.fullmatch(line) or FRAME.fullmatch(line):
            return line
        elif (match := DUMP.fullmatch(line)):
            return "ikernel: thread %s (%s pid %s): %s" % match.groups()
        elif (match := SWAP.match(line)):
            return match[0].strip()
        elif line == '[wsm-gpu] the GPU link handshake passed':
            return line
        return None

    def pump(self, stream, path):
        try:
            with path.open('x', encoding='ascii') as out, (path.parent/'render.log').open('x',encoding='ascii',buffering=1) as gpu:
                for raw in stream:
                    self.stats['lines_in'] += 1
                    if len(raw)<=65536 and raw.isascii() and raw.startswith((b'gpu-host: cb ',b'gpu-host: pipeline 0x', b'md3d ')):
                        report=raw.decode('ascii').rstrip()
                        if re.fullmatch(r'gpu-host: (?:cb [a-zA-Z0-9_/. -]{1,64}: seq \d+ from [0-9.-]+ ms ran [0-9.]+ ms:|pipeline 0x[0-9a-fA-F]+ (?:vertex |compute ))[ -~]*',report) or re.fullmatch(r'md3d [ -~]*',report):
                            if self.stats['render_bytes']+len(report)<(5<<20):
                                self.stats['render_bytes']+=len(report)+30
                                print(datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='milliseconds'),report,file=gpu)
                            else:self.stats['render_overflow']+=1
                        continue
                    if len(raw) > 4096 or not raw.isascii():
                        continue
                    got = self.select(raw.decode('ascii').strip())
                    if got:
                        if self.stats['kept'] >= 24000:
                            self.stats['over_limit'] += 1
                            continue
                        self.stats['kept'] += 1
                        ts = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%fZ')
                        out.write(ts + " " + got + "\n")
                        if self.stats['kept'] % 256 == 0:
                            out.flush()
        except Exception as exc:
            self.failed = type(exc).__name__


def summarize(folder):
    path = folder / 'observations.log'
    file_report = fs15.analyze(path)
    save(folder/'files.json', file_report)
    with path.open(encoding='ascii') as stream:
        ipc = ready_chain.analyze(stream)
    save(folder/'ready.json', ipc)
    login, active, io, snapshots, swaps = {}, [], collections.Counter(), collections.Counter(), collections.Counter()
    with path.open(encoding='ascii') as stream:
        for idx, raw in enumerate(stream, 1):
            line = TIMESTAMP.sub('', raw.rstrip())
            if m := LOGIN.fullmatch(line):
                kind, pid, tid, ticket, kr = m.groups()
                row = login.setdefault((pid, tid, ticket), dict(pid=int(pid), tid=int(tid), n=int(ticket)))
                if kind in row:
                    row["ambiguous"] = True
                row[kind] = idx
                if kr is not None:
                    row["kr"] = int(kr)
            elif m := IO.fullmatch(line):
                io[m[2]+"/"+m[1]] += 1
            elif m := DUMP.fullmatch(line):
                snapshots[m[2]] += 1
            elif m := SWAP.match(line + ' '):
                swaps[m[2]] += 1
    # This is evidence of overlap, not a causal verdict about the security service.
    for peer in ipc["trustd"]:
        for port in peer.get("ports", []):
            for hook in port["hooks"]:
                if not hook.get("transfer_lines") or not hook.get("ready"):
                    continue
                for e in hook.get("active_with_servicer", [])[:1]:
                    tid = e.get("servicer_tid")
                    matches = [g for g in file_report['groups']
                               if (g['pid'], g['tid']) == (peer["pid"], tid) and g['err'] and
                               g['first'] < e['line'] < g['last']]
                    active.append(dict(pid=peer['pid'], port=port['id'], gen=port['gen'], tid=tid,
                                       active_at=e['line'], wl=e['wl'], dequeues=len(port['dequeues']),
                                       overlapping_errors=matches[:8]))
    calls = list(login.values())
    return dict(time_source="host UTC at log receipt", ipc_capture_warning=ipc['capture_warning'],
                observed_active=active[:32], fs_limits=file_report['limit_hits'],
                loginwindow_32006=calls, selectors=dict(io), swaps=dict(swaps),
                successful_32006=sum(bool(0 < x.get('begin', 0) < x.get('end', 0) and
                                          x.get('kr') == 0 and not x.get('ambiguous')) for x in calls),
                dumped_threads=dict(snapshots), review_required=True)
