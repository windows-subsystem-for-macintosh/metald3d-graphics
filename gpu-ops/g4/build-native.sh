#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
set -eo pipefail
ulimit -c 0
bash arm-build.sh -fPIC -shared engine.cpp -ljpeg -o libwsm_panel.so
bash arm-build.sh -DWSM_TEST engine.cpp -ljpeg -o check-scanout
timeout 40 ./check-scanout panel.dxil 180
sha256sum libwsm_panel.so panel.dxil
