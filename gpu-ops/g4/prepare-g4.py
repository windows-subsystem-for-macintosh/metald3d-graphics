# SPDX-License-Identifier: GPL-3.0-or-later
from pathlib import Path
import hashlib
v=Path(__file__).resolve().parent.parent/'g3/v23'
def base(fn):
 return (v.parent/'v22'/fn).read_text().replace('v22-','v23-').replace('WSM22','WSM23').replace(' v22 ',' v23 ')
for name in ['start_desktop.py','desktopctl.py']:
 (v/name).write_text(base(name))
p=v/'launch_wsl.py'
s=base(p.name).replace('"lock16.patch")','"lock16.patch","native.patch")').replace('TOOLS = (','TOOLS = ("panel_accel.py",').replace('RESULTS = (','RESULTS = ("selftest.txt","panel/scanout.jsonl",')
s=s.replace('        v14 = ','''        for name in ("libwsm_panel.so","check-scanout","panel.dxil"):
            (root/name).write_bytes((HERE.parents[1]/'g4'/name).read_bytes())
        v14 = ''')
s=s.replace("folder.mkdir(mode=0o700)\nwith zipfile","folder.mkdir(mode=0o700)\nos.environ.update(options)\nwith zipfile")
s=s.replace('        pre += "fixture=', '''        settings={'WSM_SCANOUT':os.environ.get('WSM_SCANOUT','adreno'),'WSM_HZ':os.environ.get('WSM_HZ','30')}
        if settings['WSM_SCANOUT'] not in ('adreno','cpu') or settings['WSM_HZ'] not in ('15','24','30','45','60'):
            raise ValueError('unsupported configuration')
        pre+='options=%r\\n'%settings
        pre += "fixture=''')
p.write_text(s)
p=v/'runner.py'
s=base(p.name).replace('    result=augment(result)','    from panel_accel import install\n    result=install(augment(result))')
s=s.replace("    web = folder/'web-panel.py'",'''    web = folder/'web-panel.py' ''')
s=s.replace("    for src, dst in [(kernel,",'''    for fn in ['panel.dxil','libwsm_panel.so','panel_accel.py','check-scanout']:
        if fn=='check-scanout':(folder/fn).chmod(0o700)
        mounts.extend(['--mount',f'type=bind,src={folder}/{fn},dst=/opt/wsm/{fn},readonly'])
    for src, dst in [(kernel,''')
s=s.replace("    return mounts",'''    for lib in [Path('/usr/lib/wsl/lib'),*sorted(Path('/usr/lib/wsl/drivers').glob('qcdx8280.inf_arm64_*'))]:
        if lib.is_dir() and not lib.is_symlink():
            mounts.extend(['--mount',f'type=bind,src={lib},dst={lib},readonly'])
    if os.environ['WSM_SCANOUT']=='adreno':
        check(Path('/dev/dxg').is_char_device(),'WSL dxg missing')
        mounts.extend(['--device','/dev/dxg:rw'])
        with (folder/'selftest.txt').open('xb') as o:
            subprocess.run(['docker','run','--rm','--pull=never','--network','none',*mounts,
                        '--entrypoint','/opt/wsm/check-scanout',image,'/opt/wsm/panel.dxil','32'],
                        check=True,stdout=o,stderr=subprocess.STDOUT,timeout=45)
        check('ADRENO_PASS' in (folder/'selftest.txt').read_text(),'failed hardware check')
        announce('Adreno hardware scanout self-test passed')
    return mounts''')
s=s.replace('    flags = "--log frames,ipctrace --only loginwindow,WindowServer,tccd,trustd"','    flags = "--log frames --only WindowServer"')
s=s.replace('"IDROID_REFRESH=15"','"IDROID_REFRESH="+os.environ["WSM_HZ"],"WSM_SCANOUT="+os.environ["WSM_SCANOUT"]')
s=s.replace("    early = False","    early = True").replace("            rows = sample(cid, target)","            if target!='snapshot':continue\n            rows = sample(cid, target)")
s=s.replace('    return 0 if state[\'desktop\']', '''    final=json.loads((folder/'panel/scanout.jsonl').read_text().splitlines()[-1])
    state['scanout']=final
    check(final['published']>0 and not final['errors'],'no native scanout')
    if os.environ['WSM_SCANOUT']=='adreno':
        check(final['calls']==final['submits'] and final['gpu_ms']>0 and final['tick_freq']>0,'no D3D12 timing')
    return 0 if state['desktop']''')
s=s.replace("    state = dict(exit=1, phase='preflight', run=folder.name)","    state = dict(exit=1, phase='preflight', run=folder.name,scanout_mode=os.environ['WSM_SCANOUT'],refresh=int(os.environ['WSM_HZ']))")
s=s.replace("    prev=folder.parent/'wsm-g3-v17-20261227-001852-a8e776'","    prev=folder.parent/'wsm-g3-v17-20261227-001852-a8e776'")
s=s.replace("    summary['sampling_warning'] = (not state['sampling']['single_processes'] or\n                                   any(state['sampling']['sent'].get(k) != 2 for k in old.SERVERS))", """    summary['tracing']='frame-only; no ipc trace or thread dumps in performance mode'
    summary['ipc_capture_warning']=None
    summary['successful_32006']=None
    summary['sampling_warning']=None""")
p.write_text(s)
