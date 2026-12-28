# SPDX-License-Identifier: GPL-3.0-or-later
"""WSM host-side renderer selection. Never replace a driver on the host or in the base image."""
from pathlib import Path
import os,subprocess as sp,hashlib

ENTRY = '/opt/idroid/docker/wsm-gpu-entrypoint.sh'
SOURCE_SHA = '927a23671d2ef295c28f1bc3dd149b12d3633a6cf8bf028ca4b47a4366f097c4'
def configure(folder,bind):
    mode = os.environ['WSM_RENDERER']
    data=Path(ENTRY).read_bytes()
    if hashlib.sha256(data).hexdigest()!=SOURCE_SHA:
        raise ValueError('entrypoint digest changed')
    if data.count(b'--listen-host 0.0.0.0')!=1:raise ValueError('unexpected listener')
    data=data.replace(b'--listen-host 0.0.0.0',b'--listen-host 127.0.0.1')
    if mode=='observe':
        data=data.replace(b'"$GPU_HOST" -v --surface-ram ', b'"$GPU_HOST" -v --trace-draws --trace-pipelines --surface-ram ')
    (folder/'entrypoint.sh').write_bytes(data)
    if mode in ('reference','observe'):return
    bind(folder/'lvp-md.so','/usr/lib/aarch64-linux-gnu/libvulkan_lvp.so')
    if mode in ('lab','training',*PRODUCTION):
        dest=folder/'md'
        if mode in PRODUCTION:
            if not (dest/'r1/libmetald3d.so').is_file():raise ValueError('missing D3D12 renderer')
            if mode=='adaptive' and not (DXC/'dxc.exe').is_file():raise RuntimeError('DXC missing')
        else:dest.mkdir(mode=0o700,exist_ok=True)
        bind(dest,'/opt/wsm/md')
        os.environ['METALD3D_ENABLE']='1'
    if mode in ('inspect','training','adaptive'):
        os.environ['METALD3D_PROFILE']='1'
        if mode=='adaptive':
            Path('/tmp/md-ir').mkdir()
            sp.run(['mount','-t','tmpfs','-o','noexec,nosuid,nodev,size=64m,mode=0700','tmpfs','/tmp/md-ir'],check=True)
        else:
            (folder/'ir').mkdir()
            bind(folder/'ir','/tmp/md-ir',False)

PRODUCTION=('adaptive','hardware','verify')
DXC=Path('/mnt/c/Users/HUAWEI/AppData/Local/WSM/MetalD3D/dxc-1.10.2611.19')
def worker_start(root,state,announce):
    if os.environ['WSM_RENDERER']!='adaptive':return None
    import sys
    source=root/'worker/tools/live_worker.py'
    with (root/'worker.log').open('xb') as log:
        job=sp.Popen([sys.executable,'-B','-I','-u',str(source),str(root),'--compiler',str(DXC),'--seconds','1810'],
                     stdin=sp.DEVNULL,stdout=log,stderr=sp.STDOUT)
    state['live_compiler']='running'
    announce('on-device shader compiler started; new shaders require reference checks')
    return job

def worker_stop(root,job,state):
    if job is None:return
    (root/'stop-compiler').touch()
    try:job.wait(timeout=24)
    except sp.TimeoutExpired:
        job.terminate()
        try:job.wait(timeout=4)
        except sp.TimeoutExpired:job.kill();job.wait()
    state['live_compiler']='exited'
    state['compiler_exit']=job.returncode

def summarize(root,state):
    if state.get("renderer") in ("lab","training"):
        log=root/'render.log'
        if log.is_file():
            lines=log.read_bytes()
            if b'md3d fault=' in lines or b'md3d error=' in lines:
                raise RuntimeError('Experiment renderer fault; run rejected')
    if os.environ['WSM_RENDERER'] not in PRODUCTION:return
    import json
    path=root/'panel/metal-state.json'
    if not path.is_file() or path.is_symlink():raise RuntimeError('no MetalD3D result from guest draws')
    counters=json.loads(path.read_bytes())
    logs=(root/'render.log').read_text(encoding='ascii')
    state['metal']=counters
    if 'md3d adapter=' not in logs or 'hardware=1 timestamp_hz=' not in logs or 'md3d fault=' in logs or 'md3d error=' in logs:
        raise RuntimeError("MetalD3D hardware check failed")
    if counters['errors'] or counters['submits']<1 or counters['ticks']<=0 or counters['frequency']<=0 or counters['opportunities']!=counters['taken']+counters['software']+counters.get('memo',0):
        raise RuntimeError("no confirmed MetalD3D submission")
    if state['renderer']=='verify':
        if counters['taken'] or not counters['checks']:raise RuntimeError("unexpected shadow write")
    elif counters['taken']<=0:
        raise RuntimeError("no guest draws offloaded")
    if state.get('compiler_exit',0):raise RuntimeError("live worker failed")

def start_demos(folder,jobs,announce):
    for source in ('lab_page.py','lab_gl.py','lab_scene.py'):
        jobs.append(sp.Popen(['python3','-B','-I',str(folder/source)],stdin=sp.DEVNULL))
    test="""import urllib.request,time
opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
for port in (8787,8788,8789):
    for attempt in range(20):
        try:
            with opener.open('http://127.0.0.1:%d/'%port,timeout=1) as res:
                assert res.status==200 and res.read(128).startswith(b'<!doctype html>')
                break
        except OSError:time.sleep(.2)
    else:raise SystemExit(2)
"""
    sp.run(['python3','-I','-B','-c',test],check=True,timeout=24)
    announce('in guest Safari: 127.0.0.1:8787 (scroll), :8788 (WebGL2), :8789 (lights)')
