# SPDX-License-Identifier: GPL-3.0-or-later
"""Talk to the already configured WSM host via its existing identity-checked channel."""
import sys,subprocess as sp,json,hashlib,re,base64
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'g4'))
import link
def runps(body,timeout=40,expect=True):
    # Resolve user context on the Windows host, without transferring credentials.
    assert sp.check_output([*link.SSH,'hostname'],timeout=16).decode().strip().upper()==link.EXPECTED
    s="$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue';[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false);"+body
    p=sp.run([*link.SSH,'powershell.exe','-NoProfile','-NonInteractive','-Command','-'],input=(s.strip()+'\r\n').encode(),capture_output=True,timeout=timeout)
    if p.returncode and expect:raise RuntimeError(p.stderr.decode(errors='replace')[:580])
    return p.stdout.decode('utf8','replace').strip()
if __name__=='__main__':print(runps(sys.stdin.read()))
