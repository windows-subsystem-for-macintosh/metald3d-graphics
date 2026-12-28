#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run a single optional native viewer. Never close another WSM session."""
import argparse,os,signal,sys,re,subprocess as sp,threading,json,time,urllib.request
from pathlib import Path

HERE=Path(__file__).resolve().parent
APP=HERE/'build/x64/WSMWindow.exe'
BOOT=HERE/'native_start.py'
API='http://127.0.0.1:18081/api/status'
ID=r'wsm-g3-v26-\d{8}-\d{6}-[a-f0-9]{6}'


def boot_command(demo=False,manual=False,hz=60):
    return [sys.executable,'-B','-u',str(BOOT),'--hz',str(hz)]+(['--demo'] if demo else [])+(['--manual'] if manual else [])


def active():
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args):return None
    op=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    try:
        with op.open(API,timeout=3) as r:s=json.loads(r.read(16384))
    except OSError:
        return None
    if not isinstance(s,dict) or 'aqua' not in s or 'metal' not in s or 'frames' not in s:
        raise RuntimeError('Not a WSM panel on the expected loopback port')
    return s


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group()
    group.add_argument('--attach',action='store_true',help='use already running WSM, do not stop it on close')
    group.add_argument('--server-only',action='store_true',help='run host without viewer, e.g. for a local ARM64 client')
    group.add_argument('--check',action='store_true',help='offline package check and hidden window test, no VM')
    for option in ['fullscreen','demo','manual','raw','probe']:
        parser.add_argument('--'+option,action='store_true')
    parser.add_argument('--hz',type=int,choices=(24,30,45,60,90,120),default=60)
    args=parser.parse_args()
    cmd=boot_command(args.demo,args.manual,args.hz)
    if args.server_only:os.execv(sys.executable,cmd)
    if args.check:
        rc=sp.call([*cmd,'--check'])
        return rc or sp.call([str(APP),'--self-test'])
    if not APP.is_file():raise FileNotFoundError('Build the native window on the Windows host first')
    opts=[str(APP),'--raw' if args.raw else '--jpeg']
    if args.fullscreen:opts+=['--fullscreen']
    if args.probe:opts+=['--check','--seconds','25']
    if args.attach:
        s=active()
        if not s:sys.exit('Start WSM first or omit --attach.')
        if args.raw and 'native' not in (s.get('scanout') or {}):sys.exit('Use the native session or omit --raw.')
        return sp.call(opts)
    if active():sys.exit('A WSM session is already open. Use --attach to keep it running.')
    ready=threading.Event()
    child=sp.Popen(cmd,stdout=sp.PIPE,text=True,start_new_session=True,stdin=sp.DEVNULL)
    owned=None
    def receive():
        nonlocal owned
        for line in child.stdout:
            print(line.rstrip(),flush=True)
            m=re.search(r'Evidence directory: .*/('+ID+')$',line.rstrip())
            if m:owned=m[1]
            if line.startswith('WSM26: MateBook ') and owned:ready.set()
    pump=threading.Thread(target=receive,daemon=True);pump.start()
    result=1;viewer=None
    try:
        started=time.monotonic()
        print('Waiting for the desktop. Browser fallback: http://127.0.0.1:18081/',flush=True)
        while child.poll() is None:
            if time.monotonic()-started>1100:raise RuntimeError('No ready desktop')
            if not ready.wait(.4):continue
            s=active()
            if s and s.get('aqua')=='desktop' and s.get('connected') and s.get('power'):
                if 'native' not in (s.get('scanout') or {}):raise RuntimeError('Wrong panel')
                viewer=sp.Popen(opts)
                result=viewer.wait()
                break
            time.sleep(.4)
    except KeyboardInterrupt:
        result=130
    finally:
        if child.poll() is None:
            if ready.is_set() and owned:
                stopped=sp.call([sys.executable,'-B',str(BOOT),'--finish',owned],stdin=sp.DEVNULL)
                if stopped!=0 and child.poll() is None:child.send_signal(signal.SIGINT)
            else:
                child.send_signal(signal.SIGINT)
            print('Waiting for verification and driver cleanup...',flush=True)
        rc=child.wait()
        pump.join(timeout=8)
    return result or rc


if __name__=='__main__':sys.exit(main())
