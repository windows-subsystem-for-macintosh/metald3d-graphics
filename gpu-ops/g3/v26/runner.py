#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Runs inside one new private directory on the MateBook's ARM64 WSL."""
import collections
import contextlib
import hashlib
import json
import os
import platform
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

from diagnosis import Collector, save, summarize

HERE = Path(__file__).resolve().parent
WEB = "/opt/idroid/docker/web-panel.py"
GUEST_KERNEL = "/usr/local/bin/ikernel"
BASE = Path("/opt/wsm/base")
CAPTURE_PATH = "/tmp/wsm15panel"
TESTS = {"metalstep", "metaldev", "metaltri", "metalsurf", "metalfetch"}
SERVERS = ("loginwindow", "WindowServer", "tccd", "trustd")
ENV = ("RB_DISABLE_GPU", "CA_DISABLE_COMPUTE_BLUR", "CA_DISABLE_BACKDROP_COMPUTE",
       "CA_DISABLE_COMPUTE_COPY_BASE_MIP", "CA_DISABLE_COMPUTE_DOWNSAMPLE_BLUR")

def check(ok,message):
    if not ok:raise RuntimeError(message)



def announce(s):
    with contextlib.suppress(OSError):
        print("WSM26:", s, flush=True)


def sha256(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def panel_with_seq(data):
    # The JPEG and its sequence must be a single snapshot, even if another frame
    # arrives while writing the HTTP response. No effect on stream or pixels.
    marker = b'            elif self.path == "/frame.jpg":\n'
    left, frame = data.split(marker)
    body, right = frame.split(b'            elif self.path == "/stream.mjpg":\n')
    grab = b"                with bridge.lock:\n                    jpg = bridge.jpeg\n"
    header = b'                self.send_header("Content-Type", "image/jpeg")\n'
    check(body.count(grab) == body.count(header) == 1, 'unexpected panel source')
    body = body.replace(grab, grab+b'                    wsm_seq = bridge.frames\n')
    body = body.replace(header, header+b'                self.send_header("X-WSM-Frame", str(wsm_seq))\n')
    result = left + marker + body + b'            elif self.path == "/stream.mjpg":\n' + right
    # Only note a forwarded pointer-down, never its position or any key.
    touch = b'            return self._send_touch(phase, x, y, finger)\n'
    counter = b'                            "frames": bridge.frames,\n'
    check(result.count(touch) == result.count(counter) == 1, 'unexpected touch/status source')
    result = result.replace(touch, b"""            if phase != 0:
                return self._send_touch(phase, x, y, finger)
            with self.lock:
                before = self.frames
            sent = self._send_touch(phase, x, y, finger)
            if sent:
                with self.lock:
                    self.wsm_down = (getattr(self, 'wsm_down', (0, 0))[0] + 1, before)
            return sent
""")
    result = result.replace(counter, counter +
        b'                            "wsm_down": getattr(bridge, "wsm_down", (0, 0)),\n')
    check(result.count(b"if a > 720:")==1, "unexpected size filter")
    result=result.replace(b"if a > 720:", b"if a > 1280:").replace(b"quality=82", b"quality=94")
    from viewer import augment
    from panel_accel import install
    result=augment(result)
    if os.environ.get('WSM_SCANOUT')!='legacy':result=install(result)
    compile(result, WEB, 'exec')
    return result


def preflight(folder):
    check(platform.machine().lower() in ('aarch64', 'arm64') and platform.system() == 'Linux',
          'requires ARM64 Linux')
    check(os.getenv('WSL_DISTRO_NAME')=='WSM' and os.getuid()==0 and folder.parent==Path('/root/wsm/logs')
          and Path('/proc/1/exe').resolve()==Path('/usr/bin/tini'), 'requires isolated WSM distro session')
    check((BASE/'ready').is_file(),'WSM migration not complete')
    check(shutil.disk_usage(folder).free > 8 << 30, 'insufficient space')
    for path in ('root/.system-volume','root/private/var/.data-volume','.wsm-v10-copy'):
        check((Path('/data')/path).is_file(), 'incomplete WSM data: '+path)
    files=json.loads((folder/'inputs.json').read_bytes())['files']
    for name,digest in files.items():
        check(sha256(folder/name)==digest,'staged source changed')
    def sources(d):return {k:v for k,v in d.items() if k.startswith('src/')}
    check(sources(files)==sources(json.loads((BASE/'inputs.json').read_bytes())['files']), 'ikernel source changed; rebuild required')
    digest=sha256(BASE/'build/ikernel')
    check(digest=='13a11ed951f2ad6bb9a66993ebf854848e7a92cb9bffea35ebdd3c23f2dc3e05','ikernel digest mismatch')
    import PIL
    return 'WSM:'+digest


def idle():
    for port in (8081,27042):
        with socket.socket() as sock:
            sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
            sock.bind(('127.0.0.1',port))
            sock.listen(1)


def bind(src,dst,readonly=True):
    dst=Path(dst)
    if not dst.exists():
        if src.is_dir():dst.mkdir(parents=True)
        else:dst.touch()
    subprocess.run(['mount','--bind',str(src),str(dst)],check=True)
    if readonly:subprocess.run(['mount','-o','remount,bind,ro',str(dst)],check=True)
    check(dst.samefile(src),'bind mismatch')


def build(folder):
    import render
    tmp=folder/'tmp'
    tmp.mkdir()
    bind(tmp,'/tmp',False)
    web=folder/'web-panel.py'
    web.write_bytes(panel_with_seq(Path(WEB).read_bytes()))
    bind(web,WEB)
    bind(BASE/'build/ikernel',GUEST_KERNEL)
    (folder/'check-scanout').chmod(0o700)
    for name in ('autologin.py','panel.dxil','libwsm_panel.so','panel_accel.py','check-scanout'):
        bind(folder/name,'/opt/wsm/'+name)
    render.configure(folder,bind)
    if os.environ['WSM_SCANOUT']=='adreno' or os.environ['WSM_RENDERER'] in ('lab','training',*render.PRODUCTION):
        check(Path('/dev/dxg').is_char_device(),'WSL dxg missing')
        with (folder/'selftest.txt').open('xb') as out:
            subprocess.run(['/opt/wsm/check-scanout','/opt/wsm/panel.dxil','32'],check=True,stdout=out,stderr=subprocess.STDOUT,timeout=45)
        check('ADRENO_PASS' in (folder/'selftest.txt').read_text(),'failed hardware check')
        announce('Adreno compute device self-test passed; this is not a guest draw')


def archive(folder,kind):
    subprocess.run(['tar','-C','/data/root','-cf',str(folder/f'g2out-{kind}.tar'),'g2out'],check=True,timeout=90)


def sample():
    rows=[]
    for p in Path('/proc').glob('[0-9]*'):
        try:
            name=(p/'comm').read_text().strip()
            if name in TESTS | set(SERVERS) | {'logind'}:
                rows.append(dict(name=name,pid=int(p.name)))
        except OSError:continue
    return rows


def monitor(folder, pump, attached, cap):
    start = time.monotonic()
    early = True
    schedule = collections.deque([(11, 'snapshot'), (17, 'loginwindow'), (21, 'WindowServer'), (25, 'tccd'),
                                  (62, 'trustd'), (70, 'loginwindow'), (76, 'WindowServer'),
                                  (82, 'tccd'), (94, 'snapshot'), (165, 'snapshot'), (245, 'snapshot'), (370, 'snapshot')])
    sent = collections.Counter()
    pids = {name: set() for name in SERVERS}
    with (folder/'timeline.jsonl').open('x', encoding='utf8') as out:
        while (t := time.monotonic() - start) < 1810:
            if cap.poll() is not None: break
            code=attached.poll()
            # ikernel reports a guest-requested shutdown with 'H' (bsd_misc.cpp).
            if code==ord('H') and pump.failed is None:
                (Path(CAPTURE_PATH)/'finish').touch()
                break
            check(code is None and pump.failed is None, 'trace or guest exited early')
            if not early and (pump.early.is_set() or t >= 15):
                target = 'trustd'
                early = True
            elif schedule and t >= schedule[0][0]:
                _, target = schedule.popleft()
            else:
                time.sleep(0.15)
                continue
            if target!='snapshot':continue
            rows = sample()
            item = dict(seconds=round(t, 3), target=target, trigger=pump.early.is_set(), processes=rows)
            print(json.dumps(item), file=out, flush=True)
            for r in rows:
                check(r['name'] not in TESTS, 'unexpected G2 workload')
                if r['name'] in pids:
                    pids[r['name']].add(r['pid'])
                if r.get('dump') == 'sent':
                    sent[r['name']] += 1
            announce(f"{t:.1f}s {target} sampled")
            if target == 'trustd' and t < 15 and not sent[target]:
                schedule.appendleft((16, 'trustd'))
    return dict(seconds=round(time.monotonic()-start, 2), sent=dict(sent),
                single_processes=all(len(items) == 1 for items in pids.values()),
                pids={k: sorted(v) for k, v in pids.items()})


def boot(folder, image, state):
    idle()
    archive(folder,'prior')
    flags = "--log frames --only WindowServer"
    rb_gpu=os.environ.get('WSM_RENDERBOX')=='gpu'
    flags += ''.join(' --system-env '+v+('=0' if rb_gpu and v=='RB_DISABLE_GPU' else '=1') for v in ENV)
    state['renderbox']='gpu' if rb_gpu else 'compat'
    if os.environ['WSM_XFER']=='ring' and os.environ['WSM_SCANOUT']!='legacy':
        flags += ' --panel-socket /tmp/wsm24.sock'
    env = ["WSM_RENDERER="+os.environ["WSM_RENDERER"],"WSM_XFER="+os.environ['WSM_XFER'],"WSM_PROFILE=macos", "WSM_GPU=lavapipe", "LP_NUM_THREADS="+os.environ["LP_NUM_THREADS"], "WSM_SURFACE_RAM=1024",
           "WSM_PANEL=1280x800@128", "IDROID_REFRESH="+os.environ["WSM_HZ"],"WSM_SCANOUT="+os.environ["WSM_SCANOUT"], "IDROID_ARGS="+flags]
    shadow=folder/'ocsp-shadow'
    shadow.mkdir(mode=0o700)
    state['ocsp_shadow']=subprocess.check_output(['python3','shadow.py'],text=True,timeout=75).strip()
    bind(shadow,'/data/root/private/var/protected/trustd/private/FFFFEEEE-DDDD-CCCC-BBBB-AAAA0000011A',False)
    state.update(volume='/data',env=env,stopped=False,kernel=sha256(BASE/'build/ikernel'),
                 panel=sha256(folder/'web-panel.py'),inputs=sha256(folder/'inputs.json'),
                 supervisor=int(os.environ['WSM_SUPERVISOR']))
    save(folder/'status.json', state)
    pump = Collector()
    attached = cap = thread = job = None
    import render
    demos=[]
    guest_env=dict(os.environ,IDROID_PANEL_BIND='127.0.0.1',IDROID_WEB_PORT='8081',IDROID_DATA='/data')
    guest_env.update(item.split('=',1) for item in env)
    guest_env.pop('WSL_INTEROP',None)
    try:
        attached = subprocess.Popen(['unshare','--pid','--fork','--kill-child','--mount-proc',
                                     'tini','-g','--','bash','entrypoint.sh'], stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,env=guest_env,bufsize=1 << 18)
        thread = threading.Thread(target=pump.pump, args=(attached.stdout, folder/'observations.log'), daemon=True)
        thread.start()
        job=render.worker_start(folder,state,announce)
        state['demo']=os.environ.get('WSM_DEMO')=='1'
        if state['demo']:render.start_demos(folder,demos,announce)
        fixture=sys.stdin.buffer.read(7)
        state['login_mode']='fixture' if fixture else 'manual'
        save(folder/'status.json',state)
        cap = subprocess.Popen(['python3', '-B','-c',
                               (folder/'frames/panel_capture.py').read_text(), CAPTURE_PATH,
                               '--port','8081','--seconds','1800'],stdin=subprocess.PIPE,stdout=subprocess.DEVNULL)
        cap.stdin.write(fixture)
        cap.stdin.close()
        del fixture
        announce('MateBook http://127.0.0.1:8081/ | '+state['login_mode']+' | bounded to 30 minutes')
        state['sampling'] = monitor(folder, pump, attached, cap)
        check(cap.wait(timeout=8) in (0, 2), 'panel collector failed')
        with (folder/'frames/panel_capture.py').open('rb') as code:
            verified = subprocess.run(['python3', '-', CAPTURE_PATH, '--verify'],
                                      stdin=code, stdout=subprocess.PIPE, timeout=15)
        check(verified.returncode == cap.returncode, 'frame recheck mismatch')
    finally:
        render.worker_stop(folder,job,state)
        for proc in demos:
            proc.terminate()
            proc.wait(timeout=5)
        if attached is not None:
            # Signal this guest's namespace init, not the WSL distro or the collector.
            # If launchd ignores TERM, reaping PID 1 also reaps its detached services.
            children=Path(f'/proc/{attached.pid}/task/{attached.pid}/children')
            if attached.poll() is None:
                with contextlib.suppress(ProcessLookupError,FileNotFoundError):
                    for pid in children.read_text().split():
                        fd=os.pidfd_open(int(pid))
                        try:
                            if pid in children.read_text().split():
                                signal.pidfd_send_signal(fd,signal.SIGTERM)
                        finally:os.close(fd)
            try:
                attached.wait(timeout=15)
                state['shutdown']='guest-halt' if attached.returncode==ord('H') else 'term'
            except subprocess.TimeoutExpired:
                attached.kill()  # --kill-child is scoped to this one nested namespace
                attached.wait(timeout=10)
                state['shutdown']='namespace-reaped'
            thread.join(timeout=10)
            check(not thread.is_alive() and not pump.failed,'trace collector incomplete')
            idle()
            state['stopped']=True
        if cap is not None and cap.poll() is None:
            cap.terminate()
            cap.wait(timeout=10)
        archive(folder,'after')
        check(preflight(folder)==image,'baseline changed during test')
        state['after_verified']=True
    (folder/'tmp/wsm15panel').rename(folder/'panel')
    panel = json.loads((folder/'panel/summary.json').read_bytes())
    summary = summarize(folder)
    summary.update(panel=panel, stream=dict(pump.stats))
    summary['ipc_capture_warning'] |= bool(pump.stats['over_limit'] or pump.stats['invalid_ipc'])
    summary['tracing']='frame-only; no ipc trace or thread dumps in performance mode'
    summary['ipc_capture_warning']=None
    summary['successful_32006']=None
    summary['sampling_warning']=None
    save(folder/'summary.json', summary)
    state.update(candidate_pair=bool(panel['candidate_pair']) and verified.returncode == 0,
                 first_jpeg=bool(panel['first_jpeg']), login_returns=summary['successful_32006'],
                 ipc_warning=summary['ipc_capture_warning'], review_required=True)
    proc = [json.loads(x) for x in (folder/'panel/process.jsonl').read_text().splitlines()]
    state['finder_samples'] = sum('Finder' in x['procs'] for x in proc)
    state['dock_samples'] = sum('Dock' in x['procs'] for x in proc)
    gate=json.loads((folder/'panel/gate.json').read_text())
    state.update(login_attempts=gate['attempts'],desktop=gate['phase']=='desktop')
    if state['desktop']:
        check(sha256(folder/'panel/desktop.jpg')==gate['desktop_sha256'],'desktop capture mismatch')
    if os.environ['WSM_SCANOUT']!='legacy':
        final=json.loads((folder/'panel/scanout.jsonl').read_text().splitlines()[-1])
        state['scanout']=final
        check(final['published']>0 and not final['errors'],'no native scanout')
        if os.environ['WSM_SCANOUT']=='adreno':
            check(final['calls']==final['submits'] and final['gpu_ms']>0 and final['tick_freq']>0,'no D3D12 timing')
        if os.environ['WSM_XFER']=='ring':
            check(final['shared']==final['calls'] and final['shared']>0,'frame transport mismatch')
    render.summarize(folder,state)
    return 0 if state['desktop'] and state['finder_samples'] and state['dock_samples'] else 2


def main(folder, action):
    import fcntl
    os.umask(0o077)
    state = dict(renderer=os.environ['WSM_RENDERER'],exit=1, phase='preflight', run=folder.name,scanout_mode=os.environ['WSM_SCANOUT'],refresh=int(os.environ['WSM_HZ']))
    with (folder.parent/'.wsm-g3-v15.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            image = state['image'] = preflight(folder)
            idle()
            state['phase']='build'
            build(folder)
            import wsm_network
            servers = wsm_network.resolvers(Path('/etc/resolv.conf').read_text())
            state['network'] = 'WSL IPv4 + DNS' if servers else 'offline: no WSL IPv4 DNS'
            announce('en0: '+state['network'])
            if action == 'audit':
                state.update(exit=0, phase='audited')
            elif action == 'run':
                state['phase'] = 'boot'
                state['network_job']=wsm_network.sync(Path('/data/root'),servers)
                state.update(exit=boot(folder, image, state), phase='captured')
        except Exception as exc:
            state['error'] = type(exc).__name__
            if isinstance(exc, (RuntimeError, OSError, ValueError)):
                state['detail'] = str(exc)[:200]
            if isinstance(exc, subprocess.CalledProcessError):
                state['command'] = Path(exc.cmd[0]).name
                state['code'] = exc.returncode
        finally:
            save(folder/'status.json', state)
    return state['exit']


if __name__ == '__main__':
    def stop(signum, frame):
        raise InterruptedError("signal interrupted boot")
    for sig in (signal.SIGHUP, signal.SIGTERM):
        signal.signal(sig, stop)
    sys.exit(main(HERE, sys.argv[1]))
