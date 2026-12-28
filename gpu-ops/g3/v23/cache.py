# SPDX-License-Identifier: GPL-3.0-or-later
"""Warm only the three GPU compiler caches from this project's identical stopped test image.
Cold boot remains supported. Never export user or guest data, or use a cache from a live VM."""
import json,subprocess as sp,os,re
from pathlib import Path
def seed(folder,image,announce):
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
