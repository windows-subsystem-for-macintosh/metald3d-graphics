#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Launch and display WSM from a developer WSL terminal, forwarding only its own local panel."""
import argparse,contextlib,os,re,signal,socket,subprocess as sp,sys,time,threading,json,urllib.request
from pathlib import Path
import launch_wsl as lab
import desktopctl

ID=r'wsm-g3-v26-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}'
URL='http://127.0.0.1:18081'
SSH=['ssh','-T','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=10',
     '-o','ServerAliveInterval=15','-o','ServerAliveCountMax=3','-o','ExitOnForwardFailure=yes']

def bridge():
    if sp.check_output([*SSH,lab.REMOTE,'hostname'],stdin=sp.DEVNULL,timeout=18).decode().strip().upper()!=lab.EXPECTED:
        raise RuntimeError('host identity mismatch')
    return sp.Popen([*SSH,'-N','-L','127.0.0.1:18081:127.0.0.1:8081',lab.REMOTE],
                    stdin=sp.DEVNULL,start_new_session=True)

def close(p):
    if p and p.poll() is None:
        p.terminate()
        try:p.wait(timeout=4)
        except sp.TimeoutExpired:
            p.kill();p.wait()

def handoff(runid):
    if not re.fullmatch(ID,runid):raise ValueError('unexpected session')
    desktopctl.main(runid,'status',[])

def main():
    ap=argparse.ArgumentParser()
    opt=ap.add_mutually_exclusive_group()
    opt.add_argument('--attach',metavar='RUN_ID',help='only forward a running v26 session; Ctrl+C only closes the forward')
    opt.add_argument('--manual',action='store_true',help='manual sign-in')
    opt.add_argument('--check',action='store_true',help='offline package check')
    opt.add_argument('--finish',metavar='RUN_ID',help='end this one verified v26 session')
    opt.add_argument('--stats',nargs='?',const=15,type=int,metavar='SECONDS',help='read only: watch an already running local session for 1-600 seconds')
    ap.add_argument('--renderer',choices=['reference','observe','inspect','stock','lab','training','adaptive','hardware','verify'],default=os.environ.get('WSM_RENDERER','reference'))
    ap.add_argument('--scanout',choices=['adreno','cpu','legacy'],default=os.environ.get('WSM_SCANOUT','adreno'))
    ap.add_argument('--hz',type=int,choices=[15,24,30,45,60,90,120],default=int(os.environ.get('WSM_HZ','24')))
    ap.add_argument('--workers',type=int,choices=[1,2,3,4,5,6,7,8,10,12,16],default=int(os.environ.get('WSM_LP_THREADS','6')))
    ap.add_argument('--transport',choices=['ring','socket'],default=os.environ.get('WSM_XFER','ring'))
    ap.add_argument('--preset',choices=['default','core','balanced','compact'],default='default',help='local MetalD3D shader package')
    ap.add_argument('--renderbox-gpu',action='store_true',help='experimental SwiftUI RenderBox GPU submission')
    ap.add_argument('--demo',action='store_true',help='start session-local guest Safari examples on 127.0.0.1:8787-8789')
    ap.add_argument('--benchmark',action='store_true',help='opt in to same-session release A/B measurements (requires --demo)')
    ap.add_argument('--schedule',choices=['parallel','solo','wait','hybrid','wide'],default='hybrid',help='software rasterizer scheduling policy for the instrumented test adapter')
    ap.add_argument('--experiment',action='store_true',help='opt in to runtime performance crossovers on this isolated demo only')
    ap.add_argument('--probe-raster',action='store_true',help='instrument software tile commands, for a test session only')
    ap.add_argument('--screen-lab',action='store_true',help='dedicated raw display consumer experiment only (never normal use)')
    args=ap.parse_args()
    if args.screen_lab and not (args.experiment and args.demo and args.scanout=='adreno' and args.transport=='ring' and
                                args.renderer=='adaptive' and not args.probe_raster):
        ap.error('screen study requires adaptive, --experiment, --demo and adreno ring output')
    os.environ['WSM_SCREEN_STUDY']='1' if args.screen_lab else '0'
    if args.probe_raster and not args.experiment:
        ap.error('--probe-raster requires --experiment --demo')
    os.environ['WSM_RASTER_DIAG']='1' if args.probe_raster else '0'
    if args.experiment and not (args.demo and args.renderer in ('adaptive','hardware','lab') and not args.benchmark):
        ap.error('--experiment requires --demo and a MetalD3D renderer')
    os.environ['WSM_SCHEDULE']=args.schedule
    os.environ['WSM_EXPERIMENT']='1' if args.experiment else '0'
    if args.stats is not None:
        if not 1<=args.stats<=600 or args.benchmark or args.demo:
            ap.error('--stats accepts 1-600 seconds; use it separately from --demo or --benchmark')
        import live_stats
        return live_stats.main(args.stats)
    if args.benchmark and not (args.demo and args.renderer=='adaptive' and args.scanout=='legacy'
            and args.workers==6 and args.hz==24 and not args.renderbox_gpu
            and args.preset in ('default','balanced') and not (args.attach or args.finish)):
        ap.error('--benchmark requires --demo and the balanced adaptive 24 Hz, six-worker CPU-display setup')
    os.environ['WSM_AB']='1' if args.benchmark else '0'
    os.environ['WSM_DEMO']='1' if args.demo else '0'
    os.environ['WSM_PRESET']=args.preset
    os.environ['WSM_RENDERBOX']='gpu' if args.renderbox_gpu else 'compat'
    os.environ.update(WSM_RENDERER=args.renderer,WSM_SCANOUT=args.scanout,WSM_HZ=str(args.hz),WSM_LP_THREADS=str(args.workers),WSM_XFER=args.transport)
    if not (args.attach or args.finish):
        print('Renderer: '+args.renderer+' | Scanout: '+args.scanout+' | transfer: '+('IDFB' if args.scanout=='legacy' else args.transport)+
              ' | refresh cap: '+str(args.hz)+' | CPU workers: '+str(args.workers),flush=True)
    launch=[sys.executable,'-B','-u',str(lab.HERE/'launch_wsl.py')]
    if args.check:return sp.call([*launch,'check'])
    if args.finish:
        desktopctl.main(args.finish,'finish',[])
        return 0
    if args.attach:handoff(args.attach)
    with socket.socket() as test:
        test.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        test.bind(('127.0.0.1',18081))
    ready=threading.Event();child=None;forward=None
    runid=args.attach
    if args.attach:ready.set()
    def read():
        nonlocal runid
        for raw in child.stdout:
            line=raw.rstrip()
            print(line,flush=True)
            found=re.search(r'Evidence directory: .*/('+ID+')$',line)
            if found:runid=found[1]
            if line.startswith('WSM26: MateBook ') and runid:ready.set()
    if not args.attach:
        child=sp.Popen([*launch,'run',*(['--manual'] if args.manual else [])],
                       stdin=sp.DEVNULL,stdout=sp.PIPE,text=True,start_new_session=True)
        pump=threading.Thread(target=read,daemon=True);pump.start()
    signal.signal(signal.SIGTERM,signal.default_int_handler)
    http=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    last=None;started=time.monotonic();draw_announced=False
    try:
        while child is None or child.poll() is None:
            if not ready.wait(1):continue
            if not forward or forward.poll() is not None:
                forward=bridge()
                time.sleep(1)
                if forward.poll() is not None:
                    if args.attach:return 1
                    print('Forward unavailable; use http://127.0.0.1:8081/ on MateBook.',flush=True)
                    time.sleep(8);continue
            try:
                with http.open(URL+'/api/status',timeout=4) as r:s=json.load(r)
                if not draw_announced and (s.get('metal') or {}).get('taken',0)>0:
                    print("MetalD3D: guest draw active | "+str(s['metal']['taken'])+" D3D12 draws, "+str(s['metal']['software'])+" software",flush=True)
                    draw_announced=True
                if s['aqua']!=last:
                    print(URL+'/  |  '+s['aqua']+'  |  '+str(s['frames'])+' frames',flush=True)
                    if last is None:print('Ctrl+C: '+('detach only' if args.attach else 'stop session and collect results'),flush=True)
                    last=s['aqua']
            except (OSError,ValueError,KeyError):
                if args.attach:
                    result=sp.run([sys.executable,'-B',str(lab.HERE/'desktopctl.py'),runid,'status'],
                                  stdout=sp.DEVNULL,stderr=sp.DEVNULL)
                    if result.returncode:
                        print('Session ended or unavailable; closing forward.',flush=True)
                        return 0
            if args.attach and time.monotonic()-started>=1800:break
            time.sleep(2)
    except KeyboardInterrupt:
        if child and child.poll() is None:
            print('Ending only this session. Waiting for verified shutdown...',flush=True)
            while not ready.wait(1):
                if child.poll() is not None:break
            if runid and child.poll() is None:
                for i in range(3):
                    try:desktopctl.main(runid,'finish',[]);break
                    except sp.SubprocessError:time.sleep(3)
    finally:
        close(forward)
    if child:
        result=child.wait()
        pump.join(timeout=10)
        return result
    return 0
if __name__=='__main__':sys.exit(main())
