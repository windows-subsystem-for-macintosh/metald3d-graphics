# Live WSM graphics on Direct3D 12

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
- The [renderer](../runtime/wsm/backend.cpp) admits a consecutive run for the same target. It drains before non-whitelisted commands, a different attachment or a software draw. It uses a private target, an explicit upload heap, barriers, query timestamps, readback, and a fence. It copies only the bounding union of scissors back into guest-owned storage. Large input textures may stay resident; a previous address alone is never sufficient for a cache hit, all visible bytes of every used mip must also match.
- Static qualification is installation-specific. A pair must be present in the trusted cache. Programs are retrieved with their complete optimized-IR digest, not by entry name. A policy prefix may only refer to a unique local key. Thresholds limit when a batch starts, not the number of compatible draws it can absorb. Unsupported operations run on the original backend. A failure after an ambiguous submission stops the queue rather than replaying it on the CPU.
- Adaptive mode uses a scoped local [worker](../tools/live_worker.py). Unknown shader pairs run on the CPU while the worker compiles new variants on the same MateBook via Microsoft ARM64 DXC. The worker reads only generated compiler IR for bounded, validated requests and publishes a ready marker last. No guest application paths, keys, source archives or images are sent to a network compiler.
- New dynamic states initially run both paths. The CPU image stays authoritative. The default gate requires four reference comparisons, a minimum of two nonempty results, and a maximum difference of 2 per 8-bit channel. Flat/no-op tests alone never qualify. Once enabled, the queue periodically rechecks the result. A check is a sample, not a mathematical proof of equivalence for every input. Static programs with hardware anisotropic filtering were evaluated separately and can differ by more than two levels.
- The viewer uses cumulative successful draw counts in the test session. Its frame number, its current frame rate and the GPU command count are not interchangeable. An idle desktop is intentionally not refreshed continuously.

## Run on the prepared WSM installation

Use WSM-MetalD3D.cmd in the parent WSM tree and keep that terminal open. The loopback viewer is at http://127.0.0.1:18081/ . The launcher uses the existing isolated test guest and normal test-account HID login. Add --manual to enter credentials yourself. Ctrl+C asks only this session to end. A single lab run is bounded to 30 minutes.

| Option | Meaning |
| --- | --- |
| --check | Local patch, shader manifest and package checks. Does not boot. |
| --renderer adaptive | Qualified D3D12 draws plus on-device compilation and reference checks. |
| --renderer hardware | Only previously qualified programs. No live compiler. |
| --renderer reference | Unmodified container software driver; compare at the same size and worker count. |
| --renderer verify | GPU shadow comparisons; software supplies the visible pixels. |
| --scanout legacy | Full JPEG on CPU; the performance comparison setting. |
| --scanout adreno | Separate optional post-render color and region conversion; do not attribute this to Metal acceleration. |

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

The local controls JSON has pairs (an array of objects with pair, min_vertices and min_area), compare, min_pixels and max_batch. An empty pairs list is valid for an adaptive-only build. Add a static rule only after hardware comparison. Put each independently qualified VS:PS prefix pair in that file, not in the shader compiler. The cache directory may be empty for learning without any prior qualification.

~~~sh
mkdir -p build/wsm
python3 tools/prepare_wsm.py /scratch/lvp-build/lvp-md.so runtime/wsm/libmetald3d.so \
    build/wsm/my-cache /private/controls.json build/wsm/pkg-local
printf 'pkg-local\n' > build/wsm/CURRENT
~~~

## Limits

The live path is not a general Metal implementation. It is intentionally narrower than the offline fixture tests. It accepts selected single-sample BGRA8/RGBA8 triangle draws. Active rendering declines feedback hazards, unsupported compute, tessellation, multiple color attachments, depth/stencil and unrecognized side effects. Single-coverage snapshots in verification mode do not imply ordered fragment interlock support. Missing cache entries or compiler failures must always leave an original software path. Application coverage and speedups must be measured rather than inferred from the offline test suite.
