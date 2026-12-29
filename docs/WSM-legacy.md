# Archived Vulkan/Mesa bridge

> Frozen for regression comparison. No new backend work here. See [native Reims](WSM.md).

This repository has **two different entry points**. Only the second one is a live backend.

1. The offline Metal library translator and single-queue fixture replay read an MTLB built from a test owned by the developer. See [the replay ABI](REPLAY.md).
2. The WSM bridge takes actual draws at the graphics queue. The Metal driver, Reims objects, shader specialization, mapping, and event model remain intact. We retain WSM's existing Metal-to-SPIR-V frontend and use its optimized Mesa IR, not a second parser for guest kernel rings. Vulkan is still present at this boundary; a native Qualcomm Vulkan ICD is not required for D3D12 admission.

~~~text
macOS app or WindowServer
     Metal command encoder → Reims → metal2vulkan → specialized Mesa 25.2.8 NIR
                                                      |
                          current draw state + resource descriptions
                                   /                                \
                supported + admitted                            other draws
         HLSL + binding plan → DXC → DXIL                         llvmpipe
                  ↓                                                      |
       Adreno D3D12 DrawInstanced → fence → guest render target ←────────┘
                                                   ↓
                            IOSurface → display sender → desktop viewer
~~~

The old D3D12 display converter only changes pixels *after* drawing. For measurements of this backend we leave it disabled: the display path is the legacy full-frame CPU JPEG sender. D3D12 submissions, retired draws, software fallbacks, reference comparisons, and browser-visible frames are separate counters.

## Execution

- [The Mesa overlay](../tools/mesa_overlay.py) checks upstream hashes and inserts strictly scoped calls for direct and indexed draws on the execution thread, where descriptors and push constants are current. It also initializes Mesa's linked headless WSI on a build without X11. No system driver modification, adapter spoofing, guest binary patch, or change to the upstream Metal compiler is needed.
- [The compiler](../src/metald3d/wsm/compile.py) translates a bounded, scalarized SSA dialect, including vector assembly, half round trips, uniform branches, texture operations and some vertex-local arrays. A separate bounded program resolves uniform buffer offsets and texture/sampler tokens. The D3D12 shaders never dereference process addresses.
- [The in-process adapter](../runtime/wsm/md_draw.inc) resolves ranges against active buffer-device-address registrations and the draw's descriptor types. It widens valid vertex attributes to float4 and expands indices, preserving shader-side transformations. The MetalD3D queue uses copies of that data, not guest GPU pointers.
- The [renderer](../runtime/wsm/backend.cpp) groups consecutive draws on a target. With [segmented scheduling](../runtime/wsm/scheduling.hpp), several single-output passes may share one submission and fence. This is not simultaneous MRT. Reads, clears, target changes and sampled mip levels are checked against byte intervals for queued work. A fully matched producer mip (address, geometry, pitch and format) can feed a later consumer using a GPU copy. Unsupported hazards, resource limits, unrecognized commands and software draws drain pending work.
- The [D3D12 queue](../runtime/wsm/gpu.hpp) uses explicit upload, barriers, timestamp queries and readback. The transfer area is the union of scissors, optionally tightened by a [guarded projection](../runtime/wsm/transfer.hpp) for recognized position transforms. Ambiguous geometry, invalid coefficients or nonpositive homogeneous bounds fall back to the scissor. Retained large input textures require an exact comparison of every used mip, not merely address reuse.
- [Small layer reuse](../runtime/wsm/memo.hpp) only considers retired GPU results for independent static draws. The key includes initial target contents, programs, pipeline state, vertices, constants, texture metadata and texels. It is compared byte for byte. Queries, dynamic programs, dependent batches and shadow tests bypass it. This in-memory LRU has a 32 MiB payload budget and at most 192 entries. Results are never persisted.
- Static qualification is installation-specific. A pair must be present in the trusted cache. Programs are retrieved with their complete optimized-IR digest, not by entry name. A policy prefix may only refer to a unique local key. Thresholds limit when a batch starts, not the number of compatible draws it can absorb. Unsupported operations run on the original backend. A failure after an ambiguous submission stops the queue rather than replaying it on the CPU.
- Adaptive mode uses a scoped local [worker](../tools/live_worker.py). Unknown shader pairs run on the CPU while the worker compiles new variants on the same device (reference: MateBook E Go) via Microsoft ARM64 DXC. The worker reads only generated compiler IR for bounded, validated requests and publishes a ready marker last. No guest application paths, keys, source archives or images are sent to a network compiler.
- New dynamic states initially run both paths. The CPU image stays authoritative. The default gate requires four reference comparisons, a minimum of two nonempty results, and a maximum difference of 2 per 8-bit channel. Flat/no-op tests alone never qualify. Once enabled, the queue periodically rechecks the result. A check is a sample, not a mathematical proof of equivalence for every input. Static programs with hardware anisotropic filtering were evaluated separately and can differ by more than two levels.
- An optional [64 MiB per-user program cache](../src/metald3d/wsm/cache.py) stores DXIL and binding plans under the WSM host's private metald3d-cache directory. Keys include worker/compiler source, guest image and volume identity, stage and full IR hash. The store checks owner, permissions, file type, size, checksum and binding header. It does not remember admissions. Every new session checks the learned states again, then rechecks every 256th candidate draw. Live IR in adaptive mode uses a 64 MiB container tmpfs, not the Git tree.
- In the viewer's /api/status, metal.opportunities = taken + memo + software. **taken** counts D3D12 draws whose pixels went into the guest target. **memo** counts reuse, not new GPU draws. **software** includes reference draws; **dynamic** is a subset of taken. **checks** and **submits** measure comparisons and queue submissions respectively, not frames. A single submission may cover many draws. The viewer frame sequence changes only when there is a new picture; idle systems need not repaint.

## Run on the prepared WSM installation

Run legacy/WSM-MetalD3D.cmd from the repository root on a machine with an installed WSM distribution, and keep that terminal open. The loopback viewer is at http://127.0.0.1:18081/ . The launcher uses the existing isolated test guest and normal test-account HID login. Add --manual to enter credentials yourself. Ctrl+C asks only this session to end. A single lab run is bounded to 30 minutes.

| Option | Meaning |
| --- | --- |
| --check | Local patch, shader manifest and package checks. Does not boot. |
| --preset balanced | Tested local default: eleven calibrated rules, grouped passes, resident producers and exact small-layer reuse. |
| --preset core | Earlier four-rule policy and single-target backend, for regression checks. |
| --renderer adaptive | Qualified D3D12 draws plus on-device compilation and reference checks. |
| --renderer hardware | Only previously qualified programs. No live compiler. |
| --renderer reference | Unmodified container software driver; compare at the same size and worker count. |
| --renderer verify | GPU shadow comparisons; software supplies the visible pixels. |
| --scanout legacy | Full JPEG on CPU; the performance comparison setting. |
| --scanout adreno | Separate optional post-render color and region conversion; do not attribute this to Metal acceleration. |
| --demo | Serve three test pages on loopback inside this guest session only. |
| --renderbox-gpu | Opt in to the guest's experimental RenderBox GPU setting. Not the default; SwiftUI compatibility is not established. |

In guest Safari, use http://127.0.0.1:8787/ for the scroll test, :8788 for a WebGL triangle with center/background readback and :8789 for an animated 24-light fragment shader. Reload an animation to repeat its 12-second run. The page's animation callbacks are **not** displayed FPS. [Standalone examples](../examples/) write to the browser console instead of the local measurement endpoint. A host-only run is not a WSM test.

The standalone ZIP from the initial repository is a replay package, not a WSM system image. A fresh checkout contains **no vendor OS graphics material or machine-generated system shader cache**.

## Rebuild the local bridge

Use a private scratch tree, the same Mesa version and LLVM ABI as the WSM diagnostic image, Python 3.10+, Meson, Ninja, and the ARM64 WSL D3D12 / DXCore runtime. For the tested setup the Mesa archive is [25.2.8](https://archive.mesa3d.org/mesa-25.2.8.tar.xz), SHA-256
097842f3e49d996868b38688db87b006f7d4541e93ce86d2f341d8b3e7be7c93, and libLLVM.so.20.1 is present in the guest-host container. Do not install the scratch driver system-wide.

~~~sh
# ARM64 WSL with the appropriate build dependencies
tools/build-bridge.sh /scratch/mesa-25.2.8 /scratch/lvp-build
(cd runtime/wsm && DX=/path/to/directx-headers/usr sh build.sh)
PYTHONPATH=src python3 -m unittest discover -s tests
~~~

Cross builds use the same script with a Meson cross file, a target sysroot and target strip tool. The launcher binds the resulting lvp-md.so in the isolated container only. The ARM64 renderer requires DirectX-Headers and libDirectX-Guids, /dev/dxg, /usr/lib/wsl/lib, and read-only access to the installed user-mode driver in the WSL session.

To create a private calibration set from trusted workloads on your system, run the WSM inspection mode, exercise the workloads, then process the generated .nir files outside the source tree:

~~~sh
PYTHONPATH=src python3 -m metald3d.wsm.compile /private/ir build/wsm/my-cache
# PowerShell on the build machine:
# .\tools\compile-live.ps1 -Cache .\build\wsm\my-cache
~~~

Keep these artifacts private. For adaptive mode the on-device compiler is provisioned from [Microsoft.Direct3D.DXC](https://www.nuget.org/packages/Microsoft.Direct3D.DXC/1.10.2611.19) and verified against exact SHA-256 digests. Use the arm64 dxc.exe, dxcompiler.dll and dxil.dll together with the included notices and licenses. WSM supplies the user-local compiler path to the worker. There is no system registration or resident service.

Here is a controls JSON for an adaptive-only build without prior qualifications. It is not the locally calibrated preset. An empty cache is valid; the launcher needs a working on-device compiler in this case.

~~~json
{"schedule":["resident","memo"],"compare":4,"min_pixels":0,"max_batch":96,"pairs":[]}
~~~

Omitting schedule disables the optional optimizations. Use segments for independent targets, resident for segments plus exact producer links, and memo for static layer reuse. For each independently verified pair add an object with pair (two 12-character lowercase hexadecimal prefixes, VS:PS), min_vertices and min_area. These are admission thresholds, not hard limits on subsequent compatible draws. Keep the rules local. A wider whitelist can be slower when transfer and fence costs dominate.

~~~sh
mkdir -p build/wsm
python3 tools/prepare_wsm.py /scratch/lvp-build/lvp-md.so runtime/wsm/libmetald3d.so \
    build/wsm/my-cache /private/controls.json build/wsm/pkg-local
printf 'pkg-local\n' > build/wsm/CURRENT
~~~

## Limits

The live path is not a general Metal implementation. It is intentionally narrower than the offline fixture tests. It accepts selected single-sample BGRA8/RGBA8 triangle draws. Active rendering declines feedback hazards, unsupported compute, tessellation, multiple color attachments, depth/stencil and unrecognized side effects. Single-coverage snapshots in verification mode do not imply ordered fragment interlock support. Missing cache entries or compiler failures must always leave an original software path. Application coverage and speedups must be measured rather than inferred from the offline test suite.
