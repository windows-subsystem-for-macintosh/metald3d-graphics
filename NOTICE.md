# Provenance

MetalD3D is an independent experimental backend for WSM, not an Apple or Qualcomm project.

- The Metal test source in [tests/fixtures/metaltri.metal](tests/fixtures/metaltri.metal)
  comes from the WSM checkout of [iDroid](https://github.com/tiann/iDroid/tree/b0020f9358e0116c90ffadd4305cf24b28d32db3/tests/guest).
  The fixture and the test expectations are GPL-3.0-or-later. The original source is retained
  with its SPDX notice. The C++ harness independently expresses a subset of the same calls in D3D12.
- The optional tool in [tools/metallibc.m](tools/metallibc.m) is from WSM's G2 fixture build,
  GPL-3.0-or-later. It uses a private compiler selector; prefer the public Xcode toolchain.
- No compiled Apple libraries, firmware, driver binaries, passwords, exported system shaders,
  or vendor SDKs are tracked. The checked-in hashes and numerical measurements are test evidence.
- External dependencies: [DirectX-Headers](https://github.com/microsoft/DirectX-Headers),
  [DXC](https://github.com/microsoft/DirectXShaderCompiler) and
  [LLVM](https://llvm.org/). Install them separately under their own terms.

Architecture references:
[iDroid GPU](https://github.com/tiann/iDroid/blob/main/gpu/README.md) and
[UniXNU NativeMetal](https://unixnu.com/drivers/native-metal). The former uses a
guest/host split. The latter separates AIR translation, resource planning and hardware
submission. The target here is D3D12, not an A740 PM4 driver. This project does not depend on
Apple D3DMetal or implement Direct3D-to-Metal.

## Native Reims D3D12 host

The native build extracts only the wire and device crate from
[reims-vgpu](https://github.com/steelbrain/reims-vgpu/tree/3b899cbdf39314775630789ea9969b660c89e82a)
(GPL-2.0-or-later OR LGPL-3.0-or-later). The [wire patch](reims/wire-v3.patch)
includes the WSM/iDroid wire-v3 compatibility changes and the protected
region write-back. The headless host uses the matching external iDroid host
and Reims headers. New backend sources are GPL-3.0-or-later. Do not commit
guest images, private runtime trees or generated binaries. See [build notes](reims/README.md).

## Archived WSM execution bridge

The bridge is specific to the documented scratch version of
[Mesa](https://www.mesa3d.org/). Mesa is not vendored. The overlay tool verifies
upstream file identities, retains their license notices and inserts the project
adapter only in a separate build. The runtime uses API and format declarations
from Mesa, Microsoft DirectX-Headers and the installed WSL runtime. Distribute
neither locally generated system shader caches nor host SDKs as repository code.
See [the archived build notes](docs/WSM-legacy.md) for dependency versions.
