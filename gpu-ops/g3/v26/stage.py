# SPDX-License-Identifier: GPL-3.0-or-later
"""Stage the locally built MetalD3D cache, never a system-wide driver installation."""
from pathlib import Path
import hashlib,json,re,os
PRODUCTION=('hardware','adaptive','verify')
COMPACT_COMPILER="ee7d92064447af4142fba36ff073097049db05689167e6f5b7524becd5d3ca01"
def stage(repo,out,mode):
    if mode not in PRODUCTION: raise ValueError('Unknown production renderer')
    parent=repo/'build/wsm'
    preset=os.environ.get("WSM_PRESET","default")
    presets={"core":"pkg-a","balanced":"pkg-b","compact":"pkg-d"}
    if preset!="default" and preset not in presets:raise ValueError("Unknown preset")
    revision=presets.get(preset) or (parent/"CURRENT").read_text().strip()
    if not re.fullmatch(r'pkg-[a-z0-9-]{1,32}',revision):raise ValueError("Invalid MetalD3D build")
    pkg=parent/revision
    if pkg.resolve()!=pkg.absolute():raise ValueError("Local cache must not be a symlink")
    manifest=json.loads((pkg/'manifest.json').read_bytes())
    if manifest['abi']!='WSM25' or len(manifest['sha256'])!=2*manifest['count']+3:raise ValueError('Invalid MetalD3D manifest')
    dll='r1/libmetald3d.so'
    required={'lvp-md.so',dll,'r1/policy.txt'}
    files=manifest['sha256']
    if not required<=files.keys():raise ValueError('Missing MetalD3D components')
    keys={k[11:-5] for k in files if k.endswith('.bind')}
    if len(keys)!=manifest['count'] or {f'r1/shaders/{key}.{ext}' for key in keys for ext in ('dxil','bind')}!=files.keys()-required:
        raise ValueError('Unmatched shader objects')
    for name,digest in files.items():
        if name not in required and not re.fullmatch(r'r1/shaders/[a-f0-9]{64}\.(dxil|bind)',name):
            raise ValueError('Unexpected cache member')
        path=pkg/name
        if path.resolve()!=path or not path.is_file() or path.stat().st_size>32<<20:raise ValueError('Invalid member')
        raw=path.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=digest:raise ValueError("MetalD3D digest mismatch: "+name)
        dst=out/name if name=='lvp-md.so' else out/'md'/name
        dst.parent.mkdir(exist_ok=True,parents=True)
        dst.write_bytes(raw)
    if mode=='hardware' and not manifest['pairs']: raise ValueError("No qualified static shader pair")
    dm=out/'md'
    (dm/'revision').write_text("1\n")
    label='active' if mode=='hardware' else mode
    policy=(dm/'r1/policy.txt').read_text()
    if mode=='verify':policy='2 16384 1\n'
    (dm/'r1/mode.txt').write_text(label+' '+policy)
    if mode=='adaptive':
        paths=[repo/'tools/live_worker.py',*sorted((repo/'src/metald3d').rglob('*.py'))]
        for source in paths:
            if source.resolve()!=source or source.is_symlink():raise ValueError('Source symlink')
            # The older packages and their compiler stay byte-identical. The
            # uniform-mip branch emits an additional optional binding opcode.
            if revision=='pkg-d' and source==repo/'src/metald3d/wsm/compile.py':
                compiler=parent/'compact-compiler.py'
                if compiler.resolve()!=compiler:raise ValueError('Invalid compiler path')
                data=compiler.read_bytes()
                if hashlib.sha256(data).hexdigest()!=COMPACT_COMPILER:
                    raise ValueError('Unexpected compact binding compiler')
            else:data=(Path(__file__).with_name('live_worker.py') if source.name=='live_worker.py' else source).read_bytes()
            compile(data,str(source),'exec')
            dst=out/'worker'/source.relative_to(repo)
            dst.parent.mkdir(exist_ok=True,parents=True)
            dst.write_bytes(data)
    prefix=hashlib.sha256((pkg/'manifest.json').read_bytes()).hexdigest()
    if os.environ.get("WSM_AB")=="1":
        if revision!="pkg-b" or mode!="adaptive" or os.environ.get('WSM_DEMO')!='1':
            raise ValueError('Benchmark requires the balanced demo')
        (dm/'ab-control').write_text(prefix+'\n')
    print(f"MetalD3D: {mode} | {manifest['count']} shader variants | {manifest['pairs']} qualified pairs | {prefix[:16]}",flush=True)


def scheduling(repo,out,mode):
    dm=out/'md'
    # Keep calibrated shader rules immutable. Only the scoped Mesa adapter
    # is replaced, using a separate checksum-verified local build.
    diagnostics=os.environ.get('WSM_RASTER_DIAG')=='1'
    entry=repo.parent/'gpu-ops/g8/build'/('lvp-attribution.so' if diagnostics else 'lvp-perf.so')
    if diagnostics and os.environ.get('WSM_EXPERIMENT')!='1':raise ValueError('Missing calibration opt-in')
    if entry.resolve()!=entry or not entry.is_file():raise ValueError('Missing v26 adapter')
    code=entry.read_bytes()
    if hashlib.sha256(code).hexdigest()!=entry.with_suffix('.sha256').read_text().strip():
        raise ValueError('Invalid v26 adapter digest')
    if not code.startswith(b'\x7fELF\x02') or code[18:20]!=b'\xb7\x00':
        raise ValueError('Not an ARM64 library')
    (out/'lvp-md.so').write_bytes(code)
    if mode=='adaptive':
        w=out/'worker/tools/live_worker.py'
        content=w.read_bytes()
        if content.count(b'wsm-g3-v25-')!=1:raise ValueError('Unexpected worker session validation')
        w.write_bytes(content.replace(b'wsm-g3-v25-',b'wsm-g3-v26-'))
    tune={'parallel':0,'solo':5,'wait':2,'hybrid':7,'wide':15}[os.environ.get('WSM_SCHEDULE','hybrid')]
    if os.environ.get('WSM_EXPERIMENT')=='1':
        tune|=16
        if diagnostics:tune|=32
        (dm/'tune-opt-in').write_text('WSM26 experiment\n')
    (dm/'tune').write_text(str(tune)+'\n')
    print(f'Mesa v26 scheduling={tune} | adapter={hashlib.sha256(code).hexdigest()[:16]}',flush=True)
