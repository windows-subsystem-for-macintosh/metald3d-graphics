#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Dedicated native-output session with the tested v26 renderer and ordinary web fallback."""
import sys,os
from pathlib import Path
v26=Path(__file__).resolve().parents[1]/'g3/v26'
sys.path.insert(0,str(v26))
import start_desktop
if __name__=='__main__':
    os.environ['WSM_NATIVE_WINDOW']='1'
    sys.argv[1:]=['--renderer','adaptive','--preset','compact','--scanout','adreno','--transport','ring',
                  '--schedule','hybrid','--workers','6','--hz','60',*sys.argv[1:]]
    sys.exit(start_desktop.main())
