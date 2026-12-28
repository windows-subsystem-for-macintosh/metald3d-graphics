# SPDX-License-Identifier: GPL-3.0-or-later
"""Build an opt-in raw transport in the disposable WSM image. Standard panel source stays intact."""
from pathlib import Path

# Only the native window launcher opts into this. IDMF descriptor/sequence checks are unchanged.
FRAME = r"""
class NativeFrame:
    rect=(0,0,1280,800)
    def __init__(self,engine,data,stamp):
        self.bgra=data
        self.available_ns=stamp
        self.complete=None
        self.lock=threading.Lock()
        self.engine=engine
    def full(self):
        # Web compatibility and the WSM validation observer ask for JPEG explicitly.
        # This lazy conversion never runs on behalf of the Direct3D stream.
        with self.lock:
            if self.complete is None:
                import io
                from PIL import Image
                buf=io.BytesIO()
                image=Image.frombytes("RGB",(1280,800),self.bgra,"raw","BGRX")
                image.save(buf,"JPEG",quality=94,subsampling=2)
                self.complete=buf.getvalue()
                self.engine.native_jpeg+=1
            return self.complete
"""

ENDPOINT = r"""
            if self.path == '/desktop.bgra':
                if (self.headers.get('X-WSM-Native') != '1' or not self._same_origin_ok() or
                    not self.headers.get('Origin') or phase()!='desktop'):
                    self.send_error(HTTPStatus.FORBIDDEN)
                    return
                after=self.headers.get('X-WSM-After','0')
                with bridge.cond:
                    engine=bridge.engine
                    if engine is None or not engine.ring:
                        self.send_error(HTTPStatus.SERVICE_UNAVAILABLE)
                        return
                    engine.native_until=time.monotonic()+3.5
                    if after==str(bridge.frames):
                        bridge.cond.wait_for(lambda: after!=str(bridge.frames),timeout=.75)
                    item=bridge.jpeg
                    seq=bridge.frames
                    ready=bridge.connected and bridge.power
                raw=getattr(item,'bgra',None)
                if not ready or after==str(seq) or raw is None:
                    self.send_response(HTTPStatus.NO_CONTENT)
                    self.end_headers()
                    return
                if len(raw)!=4096000 or phase()!='desktop':
                    self.send_error(HTTPStatus.SERVICE_UNAVAILABLE)
                    return
                self.send_response(HTTPStatus.OK)
                self.send_header('Content-Type','application/octet-stream')
                self.send_header('Content-Length',str(len(raw)))
                self.send_header('X-WSM-Frame',str(seq))
                self.send_header('X-WSM-Format','BGRA8 1280 800 5120')
                self.send_header('X-WSM-Ready',str(getattr(item,'available_ns',0)))
                self.end_headers()
                self.wfile.write(raw)
                return
"""

def patch_panel(data):
    def once(a,b):
        nonlocal text
        if text.count(a)!=1:raise ValueError("unexpected panel: "+a[:64])
        text=text.replace(a,b)
    text=data.decode('utf8')
    once('class Engine:',FRAME+'\nclass Engine:')
    once('        self.full_encodes=0','''        self.full_encodes=0
        self.native_until=0.
        self.native_count=0
        self.native_acked=0
        self.native_jpeg=0
        self.native_latest=None
        self.native_force=False''')
    once('        out=C.c_void_p();rect=', '''        start=time.monotonic_ns()
        if self.ring and not fmt and self.native_until>time.monotonic() and not force:
            # Keep an immutable copy before returning this exact ring ticket. Never retain
            # a pointer across an ack; the sender may immediately overwrite this slot.
            pixels=os.pread(self.fd,4096000,slot*8192000)
            if len(pixels)!=4096000:raise RuntimeError('native frame size')
            self.native_count+=1
            s.sendall(struct.pack('<4sIIII',b'IDAK',slot,seq,0,0))
            self.native_acked+=1
            self.native_force=True
            if self.native_latest==pixels:return None
            self.native_latest=pixels
            return NativeFrame(self,pixels,start)
        if self.native_force:
            self.native_force=False
            self.native_latest=None
            force=True
        out=C.c_void_p();rect=''')
    once('            self.shared+=1', '''            direct=os.pread(self.fd,4096000,slot*8192000) if n and not fmt else None
            self.shared+=1''')
    once('        return Frame(self,C.string_at(out,n),tuple(rect),plane)', '''        result=Frame(self,C.string_at(out,n),tuple(rect),plane)
        if self.ring and direct is not None and len(direct)==4096000:
            result.bgra=direct
            result.available_ns=start
        return result''')
    once('        return dict(mode=self.mode,transport=', '''        return dict(native=self.native_count,native_acked=self.native_acked,native_jpeg=self.native_jpeg,source_clock=time.monotonic_ns()/1e6,mode=self.mode,transport=''')
    anchor="    compile(t,'web-panel.py','exec')"
    extra="""    gate='            if not self.local_view() or self.headers.get("Sec-Fetch-Site") in ("cross-site","same-site"):'+chr(10)+'                self.send_error(HTTPStatus.FORBIDDEN);return'
    change(gate,gate+%r)
""" % ENDPOINT
    once(anchor,extra+anchor)
    compile(text,'panel_accel.py','exec')
    return text.encode('utf8')
