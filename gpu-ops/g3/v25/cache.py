# SPDX-License-Identifier: GPL-3.0-or-later
"""Warm only the three GPU compiler caches from this project's identical stopped test image.
Cold boot remains supported. Never export user or guest data, or use a cache from a live VM."""
import json,subprocess as sp,os,re
from pathlib import Path
def legacy_seed(folder,image,announce):
    prev=folder.parent/'wsm-g3-v21-20261227-003626-9541b9'
    if not (prev/'status.json').is_file():return None
    s=json.loads((prev/'status.json').read_bytes())
    if not (s.get('stopped') and s.get('after_verified') and s.get('image')==image
            and s.get('volume')=='wsm-macos-data-g3-v10' and s.get('run')==prev.name
            and s.get('container')=='67effa34586facb69e9cfbc5f77d55c5a5922254b1d470a65f056ad72c513163'):return None
    cid=s['container']
    try:
        info=json.loads(sp.check_output(['docker','inspect',cid],stderr=sp.DEVNULL,timeout=10))[0]
        if info['Image']!=image or info['Name']!='/'+prev.name or info['State']['Running']:return None
        dest=folder/'gpu-warm'
        dest.mkdir(mode=0o700)
        for name in ('mesa_shader_cache','reims-vgpu-pipeline-answers','reims-vgpu-rt'):
            sp.run(['docker','cp',cid+':/root/.cache/'+name,str(dest)],check=True,timeout=30,stderr=sp.DEVNULL)
        size=0
        for f in dest.rglob('*'):
            if f.is_symlink() or not (f.is_dir() or f.is_file()) or not re.fullmatch(r'[a-zA-Z0-9_.-]{1,120}',f.name):return None
            size+=f.stat().st_size
        if size>128<<20:return None
        announce('same-image GPU cache copy, bytes='+str(size))
        return dest
    except (sp.SubprocessError,OSError):
        announce('no prior compiler cache, cold start')
        return None

APP_CACHE_COPY="""
from pathlib import Path
import os,shutil,re
base=Path('/cache-in')
out=Path('/cache-out')
total=0
for name in ('mesa_shader_cache','reims-vgpu-pipeline-answers','reims-vgpu-rt'):
    sub=base/name
    if not sub.is_dir() or sub.is_symlink(): raise ValueError('cache root')
    targets=[sub,*sub.rglob('*')]
    for p in targets:
        if p.is_symlink() or not re.fullmatch('[a-zA-Z0-9_.-]{1,120}',p.name):
            raise ValueError('cache object')
        q=out/p.relative_to(base)
        if p.is_dir():q.mkdir(parents=True,exist_ok=True)
        elif p.is_file():
            total+=p.stat().st_size
            if total>128<<20:raise ValueError('cache size')
            q.parent.mkdir(exist_ok=True,parents=True)
            with q.open('xb') as dst, p.open('rb') as src:shutil.copyfileobj(src,dst)
        else:raise ValueError('cache special file')
print(total)
"""

def seed(folder,image,announce):
    """A lab cache is never shared concurrently or across software-driver revisions."""
    import hashlib
    lib=folder/'lvp-md.so'
    if not lib.is_file():return legacy_seed(folder,image,announce)
    sha=hashlib.sha256(lib.read_bytes()).hexdigest()
    for prev in sorted(folder.parent.glob('wsm-g3-v25-*'), reverse=True):
        if prev==folder or prev.is_symlink() or not re.fullmatch('wsm-g3-v25-[0-9]{8}-[0-9]{6}-[a-f0-9]{6}',prev.name):continue
        try:
            if (prev/'status.json').is_symlink() or not (prev/'status.json').is_file():continue
            st=json.loads((prev/'status.json').read_bytes())
            if not (st.get('phase')=='captured' and st.get('after_verified') and st.get('stopped') and st.get('exit')==0 and st.get('desktop') and
                    st['image']==image and st['run']==prev.name and st['volume']=='wsm-macos-data-g3-v10'):continue
            if not (prev/'lvp-md.so').is_file() or (prev/'lvp-md.so').is_symlink():continue
            if hashlib.sha256((prev/'lvp-md.so').read_bytes()).hexdigest()!=sha:continue
            info=json.loads(sp.check_output(['docker','inspect',st['container']],timeout=12))[0]
            if info['Id']!=st['container'] or info['Image']!=image or info['Name']!='/'+prev.name or info['State']['Running']:continue
            source=prev/'gpu-warm'
            if source.resolve()!=source or not source.is_dir():continue
            if not any(m['Source']==str(source) and m['Destination']=='/root/.cache' for m in info['Mounts']):continue
            cache=folder/'gpu-warm'
            cache.mkdir(mode=0o700)
            n=sp.check_output(['docker','run','--rm','--pull=never','--network','none','--read-only','--entrypoint','python3',
                               '--mount',f'type=bind,src={source},dst=/cache-in,readonly','--mount',f'type=bind,src={cache},dst=/cache-out',
                               image,'-B','-c',APP_CACHE_COPY],timeout=50)
            announce('isolated GPU cache '+prev.name+' bytes='+str(int(n)))
            return cache
        except (OSError,ValueError,KeyError,sp.SubprocessError):
            if (folder/'gpu-warm').exists():
                announce('local GPU cache unavailable; using cold compiler')
                return None
    return legacy_seed(folder,image,announce)
