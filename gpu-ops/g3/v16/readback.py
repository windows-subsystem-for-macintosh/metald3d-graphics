# SPDX-License-Identifier: GPL-3.0-or-later
"""Read a bounded report from inside the v10 copy, mounted read-only."""
import sys, subprocess as sp, launch_wsl as l
cmd=['ssh','-T','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=10',l.REMOTE]
assert sp.check_output([*cmd,'hostname'],stdin=sp.DEVNULL).decode().strip().upper()==l.EXPECTED
run="""import subprocess as sp
from pathlib import Path
assert Path.home().name.lower()=='huawei'
volume='wsm-macos-data-g3-v10'
assert not sp.check_output(['docker','ps','--filter','volume='+volume,'-q']).strip()
image='sha256:63f4f6e9000d9ffa69f6741b43d7aff30c10cffd99948a4e19be59ab66bca34a'
sp.run(['docker','run','--rm','--read-only','--pull=never','--network','none','-i','--entrypoint','python3','--mount','type=volume,src='+volume+',dst=/data,readonly',image,'-'],input=%r,check=True)
""" % (b"from pathlib import Path\nassert Path('/data/.wsm-v10-copy').read_text()=='wsm-macos-data-g3'\nroot=Path('/data/root')\n"+sys.stdin.buffer.read())
sp.run([*cmd,'wsl.exe','-d','Ubuntu-24.04','--','python3','-'],input=run.encode(),check=True)
