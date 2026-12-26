# WSM integration boundary

The current Windows/WSL experiment uses a real hardware D3D12 queue. It does not take
over the live Metal command stream yet. WSM can run independently if this repository is absent.

## Two paths

- Live WSM hybrid: iDroid guest → Reims → metal2vulkan → Lavapipe → IOSurface →
  sealed display ring → Adreno D3D12 compute → changed JPEG regions → browser.
- MetalD3D proof: locally built MTLB → validated AIR chunks → LLVM text → narrow SSA lowering →
  HLSL → DXC-generated DXIL. Independently recorded test passes bind/upload resources,
  dispatch/rasterize on Adreno D3D12, and verify readback. There is no Vulkan adapter spoofing.

## Current ABI

| Metal subset | D3D12 representation | Constraint |
| --- | --- | --- |
| Device input/output buffers | root SRV t0 / UAV u1 | Typed byte offsets; the caller owns bounds. |
| Vertex id, UV and sample id | SV_VertexID, TEXCOORD0, SV_SampleIndex | Tested R8G8_UINT to float2 and 4x MSAA resolve. |
| Constant buffers | pixel b0/b1; vertex b2 | 16-byte float4 or 8-byte uint2 fixture layouts. |
| Previous attachment | distinct prior-pass SRV t1..t3 | Only one fragment per pixel per pass. Not ordered overlap within a draw. |
| Texture read / write | SRV t1, UAV u2 | Single mip, explicit transitions. Argument-buffer pair is flattened at bind time. |
| Samplers | static s0/s1 | Two recorded normalized clamp descriptions, point and linear. |
| half | explicit FP16 round trips on FP32 ALU | Not a claim of native 16-bit arithmetic, NaN/denormal parity or general half support. |
| Compute invocation size | fixed in the manifest | Replay dispatches exact multiples. No arbitrary threadgroup dimensions. |

## Next integration contract

1. Decode only a supported, versioned, self-contained render pass from WSM. Keep the
   iDroid handle and surface owner on the guest side, and exchange offsets, lengths,
   device-independent resource IDs and generations, not process pointers.
2. Plan resource residency, all waits, texture layouts and aliasing before submission.
   Pin immutable input ranges until the associated fence retires. If any command,
   texture format or side effect is unknown, decline the complete batch before any
   hardware write and leave it to the existing backend.
3. Precompile by library and function hashes plus layout, specialization state,
   adapter identity and compiler version. Never guess shader semantics from the name.
4. Compare actual guest-produced draws against the software reference before making
   the new path the default. A submitted command must not be replayed on another
   device after an ambiguous timeout. A GPU-only fixture success is not a desktop FPS result.

The next compatibility work is the command decoder and synchronization layer,
not translating a qualifying test library by file-name substitution.
