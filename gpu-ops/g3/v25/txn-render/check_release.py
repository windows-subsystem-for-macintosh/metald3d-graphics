#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Recreate the local integration regression record without starting a guest."""
import argparse
from pathlib import Path
import os,sys,subprocess as sp,tempfile

base=Path(__file__).resolve().parent
work=base.parent
ap=argparse.ArgumentParser()
ap.add_argument('--compact',action='store_true')
ap.add_argument('--after-restore',action='store_true',help='include the post-restore app gate regression and keep original G6 receipts')
args=ap.parse_args()
windows=[Path('/mnt/c/Users/Administrator/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe')]
jobs=[
  ('test_metal.py',0),
  ('test_ring.py',0),
  ('fs/test_fs15.py',0),
  ('ipc/test_ready_chain.py',0),
  ('start_desktop.py --check --renderer adaptive --scanout legacy',0),
  ('start_desktop.py --check --renderer adaptive --scanout legacy --demo',0),
  ('start_desktop.py --check --renderer adaptive --scanout legacy --demo --benchmark',0),
  ('start_desktop.py --check --renderer hardware --preset core --scanout legacy',0),
  ('start_desktop.py --check --renderer verify --scanout legacy',0),
  ('start_desktop.py --check --renderer reference --scanout legacy',0),
  ('start_desktop.py --check --renderer adaptive --scanout legacy --benchmark',2),
  ('start_desktop.py --stats 0',2),
]
if args.compact:
    jobs.extend([('start_desktop.py --check --renderer adaptive --preset compact --demo --scanout adreno',0),
                 ('start_desktop.py --check --renderer adaptive --preset compact --demo --benchmark --scanout legacy',2)])
out=(work/'txn-desktop' if args.after_restore else base)/'RELEASE-CHECKS.txt'
env=os.environ.copy()
env['CXX']='c++'
def capture(f,argv,rc):
    r=sp.run(argv,cwd=work,capture_output=True,timeout=80,env=env)
    print('argv',argv,'cwd',work,'exit',r.returncode,'stdout',r.stdout,'stderr',r.stderr,file=f,flush=True)
    print(' '.join(argv[2:]),r.returncode,r.stdout.strip().splitlines()[-1:] or r.stderr.strip().splitlines()[-1:],flush=True)
    if r.returncode!=rc:raise RuntimeError(f'unexpected status {r.returncode}, expected {rc}')
with tempfile.NamedTemporaryFile("w",dir=base,encoding='utf-8',delete=False) as f:
    print('CXX=c++',file=f)
    for name,rc in jobs:
        capture(f,[sys.executable,'-B',*name.split()],rc)
    if windows[0].is_file():
        if args.after_restore:
            capture(f,[str(windows[0]),'-B','txn-desktop/regression.py'],0)
        for name in ('test_desktop.py','frames/test_panel_capture.py'):
            capture(f,[str(windows[0]),'-B',name],0)
Path(f.name).replace(out)
