# SPDX-License-Identifier: GPL-3.0-or-later
"""WSM host-side renderer selection. Never replace a driver on the host or in the base image."""
from pathlib import Path
import os,subprocess as sp,hashlib

ENTRY = '/opt/idroid/docker/wsm-gpu-entrypoint.sh'
SOURCE_SHA = '927a23671d2ef295c28f1bc3dd149b12d3633a6cf8bf028ca4b47a4366f097c4'
def mount(folder,image,mounts):
    mode = os.environ['WSM_RENDERER']
    if mode == 'reference': return
    if mode in ('inspect','stock','lab','training',*PRODUCTION):
        lib=folder/'lvp-md.so'
        target='/usr/lib/aarch64-linux-gnu/libvulkan_lvp.so'
        mounts.extend(['--mount',f'type=bind,src={lib},dst={target},readonly'])
        if mode in ('lab','training',*PRODUCTION):
            dest=folder/'md'
            if mode in PRODUCTION:
                if dest.is_symlink() or not (dest/'r1/libmetald3d.so').is_file():raise ValueError('missing D3D12 renderer')
                if mode=='adaptive' and not (DXC/'dxc.exe').is_file():raise RuntimeError('DXC not provisioned; use --renderer hardware for static mode')
            else:dest.mkdir(mode=0o700)
            mounts.extend(['--mount', f'type=bind,src={dest},dst=/opt/wsm/md,readonly', '-e','METALD3D_ENABLE=1'])
        if mode=='adaptive':
            # No guest-generated IR files in the persistent copy of an ordinary session.
            mounts.extend(['--tmpfs','/tmp/md-ir:rw,noexec,nosuid,nodev,size=67108864,mode=0700','-e','METALD3D_PROFILE=1'])
        if mode in ('inspect','training'):
            ir=folder/'ir'
            ir.mkdir(mode=0o700)
            mounts.extend(['--mount',f'type=bind,src={ir},dst=/tmp/md-ir','-e','METALD3D_PROFILE=1'])
        return
    if mode != 'observe': raise ValueError('unsupported renderer')
    data=sp.check_output(['docker','run','--rm','--pull=never','--network','none','--entrypoint','cat',image,ENTRY],timeout=20)
    if hashlib.sha256(data).hexdigest()!=SOURCE_SHA:
        raise ValueError('entrypoint digest changed')
    key=b'  "$GPU_HOST" -v --surface-ram '
    if data.count(key)!=1:raise ValueError('host launch site not unique')
    target=folder/'entrypoint.sh'
    data=data.replace(key,b'  "$GPU_HOST" -v --trace-draws --trace-pipelines --surface-ram ')
    target.write_bytes(data);target.chmod(0o700)
    mounts.extend(['--mount',f'type=bind,src={target},dst={ENTRY},readonly'])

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

def start_demos(folder,cid,announce):
    """Opt-in test pages in the disposable namespace, no host port forwarding."""
    cases=(("lab_page.py",8787),("lab_gl.py",8788),("lab_scene.py",8789))
    for source,port in cases:
        sp.run(['docker','exec','-d',cid,'python3','-B','-I','-c',(folder/source).read_text()],
               check=True,stdin=sp.DEVNULL,timeout=12)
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
    sp.run(['docker','exec',cid,'python3','-I','-B','-c',test],check=True,timeout=24)
    announce('in guest Safari: 127.0.0.1:8787 (scroll), :8788 (WebGL2), :8789 (lights)')
