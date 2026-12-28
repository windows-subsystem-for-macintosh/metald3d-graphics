# SPDX-License-Identifier: GPL-3.0-or-later
"""In-memory, opt-in image staging for a bounded sink experiment. No change to shipping receiver."""

def patch_panel(data):
    def swap(a,b):
        nonlocal text
        if text.count(a)!=1:
            raise ValueError("incompatible panel study: "+a[:35])
        text=text.replace(a,b)
    text=data.decode('utf8')
    swap('        self.full_encodes=0', '''        self.force_after_sample=False
        self.sink_calls=0
        self.full_encodes=0''')
    swap('        out=C.c_void_p();rect=', '''        stamp_ns=time.monotonic_ns()
        probe=None
        if self.ring and not fmt and self.history.parent.is_dir():
            # The control is only in the host's read-only per-session mount.
            # A stale control cannot suppress any output beyond the time limit.
            try:
                hint=Path('/opt/wsm/md/screen-span')
                if not hint.is_symlink() and hint.stat().st_size<=320:
                    cfg=json.loads(hint.read_bytes())
                    left,right=cfg["start_ns"],cfg["end_ns"]
                    if (type(left) is int and type(right) is int and
                        0<right-left<=8500000000 and left<=stamp_ns<right and
                        cfg["mode"] in ("web","raw") and cfg["kind"] in ("drag","scroll") and
                        isinstance(cfg["name"],str) and cfg["name"].isascii() and cfg["name"].replace("-","").isalnum()):
                        probe=cfg
            except (OSError,KeyError,TypeError,ValueError,AttributeError):pass
        if probe:
            import zlib
            base=slot*8192000
            if probe["kind"]=="drag":
                # Same 1x Finder stripe as the browser benchmark. No pixels in the log.
                line=os.pread(self.fd,5120,base+162*5120)
                if len(line)!=5120:raise RuntimeError("short sampled row")
                best=-1;size=0;run=0
                for off in range(0,5120,16):
                    if min(line[off:off+3])>205:
                        run+=1
                        if run>size:best=off//4-4*(run-1);size=run
                    else:run=0
                value=best if size>=125 else -1
            else:
                # Digest several content bands; no cursor, scrollbar, header or Dock.
                value=0
                for y in (210,282,384,486,596,648):
                    line=os.pread(self.fd,840,base+5120*y+170*4)
                    if len(line)!=840:raise RuntimeError('short sample')
                    value=zlib.crc32(line,value)
            with (self.history.parent/'screen-cost.jsonl').open('a') as f:
                print(json.dumps(dict(ns=stamp_ns,serial=self.last_serial,kind=probe["kind"],mode=probe["mode"],name=probe["name"],value=value)),file=f)
            if probe['mode']=='raw' and not force:
                # Diagnostic consumer only, not an actual IDD. Take ownership of an
                # entire BGRA frame in RAM and release the identical generation.
                # No image is exposed or written to disk by this path.
                frame=os.pread(self.fd,4096000,base)
                if len(frame)!=4096000:raise RuntimeError("short full buffer")
                self.sink_calls+=1
                s.sendall(struct.pack('<4sIIII',b'IDAK',slot,seq,0,0))
                self.force_after_sample=True
                return None
        if self.force_after_sample:
            force=True
            self.force_after_sample=False
        out=C.c_void_p();rect=''')
    swap('        return Frame(self,C.string_at(out,n),tuple(rect),plane)', '''        obj=Frame(self,C.string_at(out,n),tuple(rect),plane)
        obj.source_ns=stamp_ns
        obj.ready_ns=time.monotonic_ns()
        return obj''')
    swap("        return dict(mode=self.mode,transport=", "        return dict(source_clock=time.monotonic_ns()/1000000,sink_calls=self.sink_calls,mode=self.mode,transport=")
    swap("                patch = None", """                stamps=(getattr(jpg,'source_ns',0),getattr(jpg,'ready_ns',0))
                patch = None""")
    swap('                if patch:self.send_header("X-WSM-Rect",patch)', '''                if stamps[0]:self.send_header("X-WSM-Stamp",",".join(map(str,(*stamps,time.monotonic_ns()))))
                if patch:self.send_header("X-WSM-Rect",patch)''')
    compile(text,'panel_accel.py','exec')
    return text.encode('utf8')
