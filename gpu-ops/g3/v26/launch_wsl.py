#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a bounded WSM G3 test payload and run it with the developer's existing SSH configuration."""
import argparse
import base64
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
REF = ROOT / 'ref/idroid-head'
REMOTE = "HUAWEI@192.168.5.247"
EXPECTED = "DESKTOP-FS5IFNH"
PATCHES = ("../v11-ipc-trace.patch", "login.patch", "fs/fs15.patch", "ipc/v15-ipc.patch", "lock16.patch","native.patch","refresh.patch")
TOOLS = ("wsm_network.py","render.py","panel_accel.py","runner.py", "autologin.py", "viewer.py", "shadow.py", "diagnosis.py", "frames/panel_capture.py", "fs/fs15.py", "ipc/ready_chain.py")
RESULTS = ("panel/screen-cost.jsonl","panel/metal-state.json","live-compiler.jsonl","panel/scene.jsonl","panel/webkit.jsonl","panel/webgl.jsonl","render.log","selftest.txt","panel/scanout.jsonl","status.json", "build.txt", "previous.json", "files.json", "ready.json",
           "summary.json", "timeline.jsonl", "panel/summary.json", "panel/gate.json", "panel/desktop.jpg", "panel/controls.jsonl", "panel/events.jsonl",
           "panel/process.jsonl", "panel/hid.jsonl", "panel/latest.jpg", "panel/first.jpg", "panel/a.jpg", "panel/b.jpg", "observations.log")
# Generated program uses a fresh per-run private directory, never another agent's checkout.
HEADER = r"""
import base64, hashlib, io, json, os, sys, subprocess, zipfile
from pathlib import Path
os.umask(0o077)
home = Path.home()
if os.getenv('WSL_DISTRO_NAME')!='WSM' or home != Path('/root') or not (home/'wsm/logs').is_dir():
    raise RuntimeError("unexpected remote WSL account or workspace")
folder = home / 'wsm/logs' / run_id
"""
STAGE = r"""
if hashlib.sha256(blob).hexdigest() != digest:
    raise RuntimeError("transfer digest mismatch")
folder.mkdir(mode=0o700)
os.environ.update(options)
os.environ['WSM_SUPERVISOR']=str(os.getpid())
os.chdir(folder)
with zipfile.ZipFile(io.BytesIO(blob)) as z:
    for name in z.namelist():
        if not (folder / name).resolve().is_relative_to(folder):
            raise RuntimeError("unexpected archive name")
        z.extract(name, folder)
print("WSM26: staged "+run_id, flush=True)
cmd = ["unshare","--mount","--pid","--fork","--kill-child","--mount-proc","tini","--",sys.executable, "-u", "runner.py", action]
with subprocess.Popen(cmd,cwd=folder,stdin=subprocess.PIPE,start_new_session=True) as proc:
    try:
        proc.communicate(fixture)
    except KeyboardInterrupt:
        print('Ending this WSM session...',flush=True)
        import time
        panel=folder/'tmp/wsm15panel'
        while proc.poll() is None and not panel.is_dir():
            time.sleep(.2)
        if panel.is_dir():(panel/'finish').touch()
        proc.wait()
    rc=proc.returncode
"""
FETCH = r"""
for name in results:
    p = folder / name
    if not p.is_file() or p.is_symlink() or not p.resolve().is_relative_to(folder):
        continue
    if p.stat().st_size > (6 << 20):
        print("WSM26: not transferred, above size limit: "+name, flush=True)
        continue
    data = p.read_bytes()
    print("WSM26-FILE", name, hashlib.sha256(data).hexdigest(), base64.b64encode(data).decode(), flush=True)
print("WSM26: exit", rc, flush=True)
sys.exit(rc)
"""


def bundle():
    with tempfile.TemporaryDirectory(prefix='wsm-g5-stage-') as temp:
        root = Path(temp)
        src = root / 'src'
        for rel in ('CMakeLists.txt', 'guest/installer/adhoc_sign.h', 'LICENSE'):
            (src / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(REF / rel, src / rel)
        for item in (REF/'kernel').rglob('*'):
            if item.is_file() and item.suffix in {'.cpp', '.h', '.S', '.inc'}:
                if item.is_symlink():
                    raise RuntimeError("refusing source symlink")
                target = src / item.relative_to(REF)
                target.parent.mkdir(exist_ok=True, parents=True)
                shutil.copyfile(item, target)
        if 'type != kRgfxClient && index == kIOGPUTrapBackgroundAppRole' not in (src/'kernel/gpu.cpp').read_text():
            raise RuntimeError("missing G2 GPU baseline")
        files = {}
        for rel in PATCHES:
            patch = (HERE / rel).resolve()
            files[patch.name] = hashlib.sha256(patch.read_bytes()).hexdigest()
            data = patch.read_bytes()
            if rel == 'ipc/v15-ipc.patch' and b'\r\n' not in (src/'kernel/ipc.cpp').read_bytes():
                data = data.replace(b'\r\n', b'\n')
            subprocess.run(['git', 'apply', '--whitespace=error-all', '-'], input=data, cwd=src, check=True)
        demo=('lab_page.py','lab_gl.py','lab_scene.py') if os.environ.get('WSM_DEMO')=='1' else ()
        for rel in (*TOOLS,*demo):
            (root/rel).parent.mkdir(parents=True, exist_ok=True)
            code = (HERE/rel).read_bytes()
            if rel=='panel_accel.py' and os.environ.get('WSM_NATIVE_WINDOW')=='1':
                if os.environ.get('WSM_XFER')!='ring' or os.environ.get('WSM_SCANOUT')!='adreno' or os.environ.get('WSM_SCREEN_STUDY')=='1':
                    raise ValueError('Native window needs the Adreno ring and no sink experiment')
                import importlib.util
                spec=importlib.util.spec_from_file_location('wsm_native',HERE.parents[1]/'g9/native_panel.py')
                native=importlib.util.module_from_spec(spec)
                spec.loader.exec_module(native)
                code=native.patch_panel(code)
            if rel=='panel_accel.py' and os.environ.get('WSM_SCREEN_STUDY')=='1':
                if os.environ.get('WSM_EXPERIMENT')!='1':raise ValueError('not a study')
                from display_study import patch_panel
                code=patch_panel(code)
            compile(code, rel, 'exec')
            (root / rel).write_bytes(code)
        (root/'dev.wsm.network.plist').write_bytes((HERE/'dev.wsm.network.plist').read_bytes())
        for name in ("libwsm_panel.so","check-scanout","panel.dxil"):
            (root/name).write_bytes((HERE.parents[1]/'g4/ring'/name).read_bytes())
        from stage import stage,PRODUCTION,scheduling
        if os.environ.get('WSM_RENDERER') in PRODUCTION:
            stage(ROOT/'MetalD3D',root,os.environ['WSM_RENDERER'])
            scheduling(ROOT/'MetalD3D',root,os.environ['WSM_RENDERER'])
        elif os.environ.get('WSM_RENDERER')=='lab' and os.environ.get('WSM_EXPERIMENT')=='1':
            (root/'md').mkdir(mode=0o700)
            scheduling(ROOT/'MetalD3D',root,'lab')
        elif os.environ.get('WSM_RENDERER') in ('inspect','stock','lab','training'):
            adapter='libvulkan_lvp.so'
            if os.environ.get('WSM_RENDERER') in ('lab','training') and os.environ.get('WSM_GROUP_LAB')=='1':
                adapter='lvp-group.so'
            data=(ROOT/'MetalD3D/build/wsm'/adapter).read_bytes()
            if not (data[:5]==b'\x7fELF\x02' and data[18:20]==b'\xb7\x00'):raise ValueError('ARM64 adapter required')
            (root/'lvp-md.so').write_bytes(data)
        out = io.BytesIO()
        with zipfile.ZipFile(out, 'w', compression=zipfile.ZIP_DEFLATED) as z:
            manifest = {}
            for p in sorted(root.rglob('*')):
                if p.is_file():
                    name = p.relative_to(root).as_posix()
                    data = p.read_bytes()
                    manifest[name] = hashlib.sha256(data).hexdigest()
                    z.writestr(zipfile.ZipInfo(name), data, compress_type=zipfile.ZIP_DEFLATED)
            z.writestr(zipfile.ZipInfo('inputs.json'),
                       json.dumps(dict(patches=files, files=manifest), sort_keys=True),
                       compress_type=zipfile.ZIP_DEFLATED)
        return out.getvalue()


def lab_fixture():
    # Read only the single documented, public test fixture for this image, never OS credentials.
    m=re.search(r'sign in as \x60darwin\x60 with the password \x60([a-z]{6})\x60',(REF/'README.md').read_text())
    if not m or m.group(1)!='darwin': raise ValueError('unexpected fixture; use --manual')
    return m.group(1).encode('ascii')


def program(run_id, action, data, manual=False):
    if not re.fullmatch(r'wsm-g3-v26-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}', run_id):
        raise ValueError('invalid run id')
    pre = f"run_id={run_id!r}\naction={action!r}\nresults={RESULTS!r}\nrc=0\n" + HEADER
    if action != "fetch":
        pre += "digest=%r\npayload=%r\n" % (hashlib.sha256(data).hexdigest(), base64.b64encode(data))
        settings={'WSM_SCANOUT':os.environ.get('WSM_SCANOUT','adreno'),'WSM_HZ':os.environ.get('WSM_HZ','24')}
        if settings['WSM_SCANOUT'] not in ('adreno','cpu','legacy') or settings['WSM_HZ'] not in ('15','24','30','45','60','90','120'):
            raise ValueError('unsupported configuration')
        threads=os.environ.get('WSM_LP_THREADS','6')
        if threads not in ('1','2','3','4','5','6','7','8','10','12','16'):raise ValueError('invalid LP thread count')
        settings['LP_NUM_THREADS']=threads
        settings['WSM_XFER']=os.environ.get('WSM_XFER','ring')
        if settings['WSM_XFER'] not in ('ring','socket'):raise ValueError('invalid transport')
        settings['WSM_DEMO']='1' if os.environ.get('WSM_DEMO')=='1' else '0'
        settings['WSM_RENDERBOX']=os.environ.get('WSM_RENDERBOX','compat')
        if settings['WSM_RENDERBOX'] not in ('compat','gpu'):raise ValueError('invalid RenderBox choice')
        settings['WSM_RENDERER']=os.environ.get('WSM_RENDERER','reference')
        if settings['WSM_RENDERER'] not in ('reference','observe','inspect','stock','lab','training','adaptive','hardware','verify'):raise ValueError('unknown renderer')
        pre+='options=%r\n'%settings
        pre += "fixture=%r\n" % (lab_fixture() if action=="run" and not manual else b"") + "blob = base64.b64decode(payload, validate=True)\n" + STAGE
    return (pre + FETCH).encode('ascii')


def receive(line, folder):
    if line.startswith(b'WSM26-FILE '):
        _, raw, digest, b64 = line.rstrip(b'\r\n').split(b' ', 3)
        rel = raw.decode('ascii')
        if rel not in RESULTS or len(b64) > 9 << 20:
            raise ValueError('unexpected returned file')
        data = base64.b64decode(b64, validate=True)
        if hashlib.sha256(data).hexdigest().encode() != digest:
            raise ValueError('returned file digest mismatch')
        path = folder / rel
        if not path.resolve().is_relative_to(folder.resolve()):
            raise ValueError("unexpected output path")
        path.parent.mkdir(mode=0o700, exist_ok=True, parents=True)
        with path.open('xb') as f:
            f.write(data)
        print("Received", rel, len(data), flush=True)
    elif line.startswith(b'WSM26:'):
        print(line.decode('ascii', 'replace').strip()[:480], flush=True)


def main():
    os.umask(0o077)
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('action', choices=['check', 'audit', 'run', 'fetch'])
    ap.add_argument('--id', help='recover results from an existing v26 run with fetch')
    ap.add_argument('--manual',action='store_true',help='leave sign-in to the interactive lab panel')
    opt = ap.parse_args()
    if (opt.action == 'fetch') != bool(opt.id):
        ap.error('only fetch takes and requires --id')
    data = b'' if opt.action == 'fetch' else bundle()
    run_id = opt.id or time.strftime("wsm-g3-v26-%Y%m%d-%H%M%S-") + os.urandom(3).hex()
    payload = program(run_id, opt.action, data, opt.manual)
    compile(payload, 'stage.py', 'exec')
    if opt.action == 'check':
        print('Offline patch and package checks passed.', len(data), 'bytes SHA256', hashlib.sha256(data).hexdigest())
        return 0
    cmd = ['ssh', '-T', '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes', '-o',
           'ConnectTimeout=10', '-o', 'ServerAliveInterval=15', '-o', 'ServerAliveCountMax=4', REMOTE]
    machine = subprocess.check_output([*cmd, 'hostname'], timeout=22).decode('ascii').strip()
    if machine.upper() != EXPECTED:
        raise RuntimeError('unexpected SSH host')
    folder = ROOT/'wsm-logs'/run_id
    if opt.id:
        folder = folder.with_name(run_id+'-fetch-'+os.urandom(3).hex())
    folder.mkdir(mode=0o700)
    print("Target verified. Evidence directory:", folder, flush=True)
    print("If interrupted, recover without rebooting: python3", __file__, "fetch --id", run_id, flush=True)
    with subprocess.Popen([*cmd, 'wsl.exe', '-d', 'WSM', '-u', 'root', '--exec', 'python3', '-'],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as p:
        p.stdin.write(payload)
        p.stdin.close()
        for line in p.stdout:
            receive(line, folder)
        rc = p.wait()
    if (folder/'status.json').is_file():
        st = json.loads((folder/'status.json').read_bytes())
        print(json.dumps(st, indent=2))
        if not rc:
            rc = st['exit']
    elif not rc:
        raise RuntimeError("incomplete transfer, no status")
    return rc


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (subprocess.SubprocessError, OSError, RuntimeError, ValueError) as exc:
        sys.exit("WSM26: " + str(exc))
