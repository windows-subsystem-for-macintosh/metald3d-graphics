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
import baseline as old
from diagnosis import Collector, save, summarize
from fs import fs15

HERE = Path(__file__).resolve().parent
WEB = "/opt/idroid/docker/web-panel.py"
GUEST_KERNEL = "/usr/local/bin/ikernel"
OLD_LOG = "wsm-g3-v14-run-20261226-192712"
CAPTURE_PATH = "/tmp/wsm15panel"
check = old.require


def announce(s):
    with contextlib.suppress(OSError):
        print("WSM25:", s, flush=True)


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
    check(os.getuid() != 0 and folder.parent == Path.home()/'wsm/logs', 'wrong execution directory')
    check(shutil.disk_usage(folder).free > 8 << 30, 'insufficient space')
    for name, digest in json.loads((folder/'inputs.json').read_bytes())['files'].items():
        check(sha256(folder/name) == digest, 'staged source changed')
    prev = folder.parent/OLD_LOG
    check((prev/'g2out-v14-round').is_dir() and any((prev/'g2out-v14-round').iterdir()),
          'v14 archive missing')
    previous = prev/'container.log'
    if previous.exists():
        with previous.open('rb') as fp:
            identity = hashlib.file_digest(fp, 'md5').hexdigest()
        if identity == '6e01ba69c51d4d16327b32909c4c0526':
            save(folder/'previous.json', fs15.analyze(previous))
        else:
            announce('v14 digest mismatch, omitted historical analysis')
    state = old.preflight()
    check(state == 'sha256:63f4f6e9000d9ffa69f6741b43d7aff30c10cffd99948a4e19be59ab66bca34a',
          'unexpected diagnostic base image')
    check(old.docker('run', '--rm', '--pull=never', '--network', 'none', '--entrypoint', 'python3',
                     state, '-c', 'import PIL; print("ready")') == 'ready', 'image lacks Pillow')
    return state


def idle():
    for vol in (old.SOURCE, old.COPY):
        old.check_idle(vol)
    running = old.docker("ps", "--format", "{{.Names}} {{.Image}}").lower().splitlines()
    check(not any(row.startswith(('wsm-g3', 'wsm-mac', 'wsm-g2')) or 'wsm-idroid:' in row
                  for row in running), 'concurrent WSM run')
    with socket.socket() as s:
        # Docker's previous loopback connection can be in TIME_WAIT after a clean stop.
        s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        s.bind(('127.0.0.1', 8081))
        s.listen(1)  # still reject an active listener; never stop it


def build(folder, image):
    prev=folder.parent/'wsm-g3-v24-20261227-021205-6de2ce'
    def sources(d):
        return {k:v for k,v in json.loads((d/'inputs.json').read_bytes())['files'].items() if k.startswith('src/')}
    if (prev/'build/ikernel').is_file() and sha256(prev/'build/ikernel')=='6dd5f11c22a798de1b24e8035a23511bd10df88deaf20ffd28632e34d73ab168' and sources(folder)==sources(prev):
        announce('same source, reusing verified v24 build')
        (folder/'build').mkdir()
        shutil.copy2(prev/'build/ikernel',folder/'build/ikernel')
        check(sha256(folder/'build/ikernel')=='6dd5f11c22a798de1b24e8035a23511bd10df88deaf20ffd28632e34d73ab168','copy mismatch')
    else:
        announce('compiling ikernel from isolated source')
        with (folder/'build.txt').open('xb') as log:
            for cmd in (["cmake", "-S", "src", "-B", "build", "-G", "Ninja", "-DCMAKE_BUILD_TYPE=RelWithDebInfo"],
                        ["cmake", "--build", "build", "--parallel", "4"]):
                subprocess.run(cmd, cwd=folder, check=True, stdout=log, stderr=subprocess.STDOUT, timeout=480)
    kernel = folder/'build/ikernel'
    with kernel.open('rb') as fp:
        header = fp.read(20)
    check(header.startswith(b'\x7fELF\x02\x01') and header[18:20] == b'\xb7\x00', 'not AArch64 ELF')
    web = folder/'web-panel.py' 
    original = subprocess.check_output(['docker', 'run', '--rm', '--pull=never', '--network', 'none',
                                        '--entrypoint', 'cat', image, WEB], timeout=90)
    web.write_bytes(panel_with_seq(original))
    mounts = ['--mount', f'type=bind,src={folder}/autologin.py,dst=/opt/wsm/autologin.py,readonly']
    for fn in ['panel.dxil','libwsm_panel.so','panel_accel.py','check-scanout']:
        if fn=='check-scanout':(folder/fn).chmod(0o700)
        mounts.extend(['--mount',f'type=bind,src={folder}/{fn},dst=/opt/wsm/{fn},readonly'])
    for src, dst in [(kernel, GUEST_KERNEL), (web, WEB)]:
        mounts.extend(['--mount', f'type=bind,src={src},dst={dst},readonly'])
    digests = old.docker('run', '--rm', '--pull=never', '--network', 'none', *mounts,
                         '--entrypoint', 'sha256sum', image, GUEST_KERNEL, WEB)
    check([s.split()[0] for s in digests.splitlines()] == [sha256(kernel), sha256(web)],
          'container bind verification failed')
    from render import mount
    mount(folder,image,mounts)
    use_metal=os.environ.get('WSM_RENDERER') in ('lab','hardware','verify','training','adaptive')
    if os.environ['WSM_SCANOUT']=='legacy' and not use_metal:return mounts
    for lib in [Path('/usr/lib/wsl/lib'),*sorted(Path('/usr/lib/wsl/drivers').glob('qcdx8280.inf_arm64_*'))]:
        if lib.is_dir() and not lib.is_symlink():
            mounts.extend(['--mount',f'type=bind,src={lib},dst={lib},readonly'])
    if os.environ['WSM_SCANOUT']=='adreno' or use_metal:
        check(Path('/dev/dxg').is_char_device(),'WSL dxg missing')
        mounts.extend(['--device','/dev/dxg:rw'])
        with (folder/'selftest.txt').open('xb') as o:
            subprocess.run(['docker','run','--rm','--pull=never','--network','none',*mounts,
                        '--entrypoint','/opt/wsm/check-scanout',image,'/opt/wsm/panel.dxil','32'],
                        check=True,stdout=o,stderr=subprocess.STDOUT,timeout=45)
        check('ADRENO_PASS' in (folder/'selftest.txt').read_text(),'failed hardware check')
        announce('Adreno compute device self-test passed; this is not a guest draw')
    return mounts


def archive(folder, image, kind):
    # No guest output is exported over SSH. Preserve the directory locally on each side of a boot.
    with (folder/f'g2out-{kind}.tar').open('xb') as target:
        subprocess.run(['docker', 'run', '--rm', '--pull=never', '--network', 'none', '--entrypoint', 'tar',
                        *old.mounted(old.COPY), image, '-C', '/data/root', '-cf', '-', 'g2out'],
                       stdout=target, check=True, timeout=90)


def sample(cid, target):
    data = subprocess.run(['docker', 'exec', '-i', cid, 'python3', '-', '_inside', target],
                          input=Path(old.__file__).read_bytes(), stdout=subprocess.PIPE,
                          timeout=15, check=True).stdout
    return json.loads(data)


def monitor(folder, cid, pump, attached, cap):
    start = time.monotonic()
    early = True
    schedule = collections.deque([(11, 'snapshot'), (17, 'loginwindow'), (21, 'WindowServer'), (25, 'tccd'),
                                  (62, 'trustd'), (70, 'loginwindow'), (76, 'WindowServer'),
                                  (82, 'tccd'), (94, 'snapshot'), (165, 'snapshot'), (245, 'snapshot'), (370, 'snapshot')])
    sent = collections.Counter()
    pids = {name: set() for name in old.SERVERS}
    with (folder/'timeline.jsonl').open('x', encoding='utf8') as out:
        while (t := time.monotonic() - start) < 1810:
            if cap.poll() is not None: break
            check(attached.poll() is None and pump.failed is None, 'trace or container exited early')
            if not early and (pump.early.is_set() or t >= 15):
                target = 'trustd'
                early = True
            elif schedule and t >= schedule[0][0]:
                _, target = schedule.popleft()
            else:
                time.sleep(0.15)
                continue
            if target!='snapshot':continue
            rows = sample(cid, target)
            item = dict(seconds=round(t, 3), target=target, trigger=pump.early.is_set(), processes=rows)
            print(json.dumps(item), file=out, flush=True)
            for r in rows:
                check(r['name'] not in old.TESTS, 'unexpected G2 workload')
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


def boot(folder, image, mounts, state):
    idle()
    archive(folder, image, 'prior')
    flags = "--log frames --only WindowServer"
    rb_gpu=os.environ.get('WSM_RENDERBOX')=='gpu'
    flags += ''.join(' --system-env '+v+('=0' if rb_gpu and v=='RB_DISABLE_GPU' else '=1') for v in old.ENV)
    state['renderbox']='gpu' if rb_gpu else 'compat'
    if os.environ['WSM_XFER']=='ring' and os.environ['WSM_SCANOUT']!='legacy':
        flags += ' --panel-socket /tmp/wsm24.sock'
    env = ["WSM_RENDERER="+os.environ["WSM_RENDERER"],"WSM_XFER="+os.environ['WSM_XFER'],"WSM_PROFILE=macos", "WSM_GPU=lavapipe", "LP_NUM_THREADS="+os.environ["LP_NUM_THREADS"], "WSM_SURFACE_RAM=1024",
           "WSM_PANEL=1280x800@128", "IDROID_REFRESH="+os.environ["WSM_HZ"],"WSM_SCANOUT="+os.environ["WSM_SCANOUT"], "IDROID_ARGS="+flags]
    old.check_idle(old.COPY)
    check(old.helper(image, 'check')['isolated'], 'lost v10 isolation')
    refvol = 'wsm-macos-data'
    old.check_idle(refvol)
    check(old.docker('volume','inspect','--format','{{.Name}}',refvol)==refvol,'reference unavailable')
    shadow = folder/'ocsp-shadow'
    shadow.mkdir(mode=0o700)
    dst = '/data/root/private/var/protected/trustd/private/FFFFEEEE-DDDD-CCCC-BBBB-AAAA0000011A'
    result = subprocess.check_output(['docker','run','--pull=never','--rm','--network','none','--read-only',
              *old.mounted(old.COPY), '--mount','type=volume,src='+refvol+',dst=/ref,readonly,volume-nocopy',
              '--mount',f'type=bind,src={shadow},dst=/shadow','-i','--entrypoint','python3',image,'-'],
              input=(folder/'shadow.py').read_bytes(),timeout=75).decode().strip()
    announce(result)
    state['ocsp_shadow'] = result
    mounts.extend(['--mount',f'type=bind,src={shadow},dst={dst}'])
    from cache import seed
    cache=seed(folder,image,announce)
    state['warm_cache']=bool(cache)
    if cache: mounts.extend(['--mount',f'type=bind,src={cache},dst=/root/.cache'])
    cid = old.docker('create', '--pull=never', '--name', folder.name, '--platform', 'linux/arm64',
                     '--restart=no', '--security-opt', 'seccomp=unconfined', '--log-driver', 'none',
                     *[word for item in env for word in ['-e', item]], *old.mounted(old.COPY, False),
                     *mounts, '-p', '127.0.0.1:8081:8080', image)
    state.update(container=cid, volume=old.COPY, env=env, stopped=False, kernel=sha256(folder/'build/ikernel'),
                 panel=sha256(folder/'web-panel.py'), inputs=sha256(folder/'inputs.json'))
    save(folder/'status.json', state)
    pump = Collector()
    attached = cap = thread = job = None
    import render
    try:
        attached = subprocess.Popen(['docker', 'start', '-a', cid], stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, bufsize=1 << 18)
        thread = threading.Thread(target=pump.pump, args=(attached.stdout, folder/'observations.log'), daemon=True)
        thread.start()
        for i in range(35):
            if old.docker('inspect', '-f', '{{.State.Running}}', cid) == 'true':
                break
            check(attached.poll() is None, "start failed")
            time.sleep(.25)
        else:
            raise RuntimeError("start timed out")
        job=render.worker_start(folder,state,announce)
        state['demo']=os.environ.get('WSM_DEMO')=='1'
        if state['demo']:render.start_demos(folder,cid,announce)
        fixture=sys.stdin.buffer.read(7)
        state['login_mode']='fixture' if fixture else 'manual'
        save(folder/'status.json',state)
        cap = subprocess.Popen(['docker', 'exec', '-i', cid, 'python3', '-B','-c',
                               (folder/'frames/panel_capture.py').read_text(), CAPTURE_PATH,
                               '--port','8080','--seconds','1800'],stdin=subprocess.PIPE,stdout=subprocess.DEVNULL)
        cap.stdin.write(fixture)
        cap.stdin.close()
        del fixture
        announce('MateBook http://127.0.0.1:8081/ | '+state['login_mode']+' | bounded to 30 minutes')
        state['sampling'] = monitor(folder, cid, pump, attached, cap)
        check(cap.wait(timeout=8) in (0, 2), 'panel collector failed')
        with (folder/'frames/panel_capture.py').open('rb') as code:
            verified = subprocess.run(['docker', 'exec', '-i', cid, 'python3', '-', CAPTURE_PATH, '--verify'],
                                      stdin=code, stdout=subprocess.PIPE, timeout=15)
        check(verified.returncode == cap.returncode, 'frame recheck mismatch')
    finally:
        render.worker_stop(folder,job,state)
        subprocess.run(['docker', 'stop', '-t', '15', cid], stdout=subprocess.DEVNULL, check=True, timeout=45)
        state['stopped'] = old.docker('inspect', '-f', '{{.State.Running}}', cid) == 'false'
        check(state['stopped'], 'test container did not stop')
        if cap is not None:
            cap.wait(timeout=10)
        if attached is not None:
            attached.wait(timeout=10)
            thread.join(timeout=10)
            check(not thread.is_alive() and not pump.failed, 'trace collector incomplete')
        old.check_idle(old.COPY)
        archive(folder, image, 'after')
        check(old.preflight() == image, 'baseline changed during test')
        state['after_verified'] = True
    old.docker('cp', cid+':'+CAPTURE_PATH, str(folder/'panel'))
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
            if action == 'audit':
                state.update(exit=0, phase='audited')
            elif action == 'run':
                state['phase'] = 'build'
                mounts = build(folder, image)
                state['phase'] = 'boot'
                state.update(exit=boot(folder, image, mounts, state), phase='captured')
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
