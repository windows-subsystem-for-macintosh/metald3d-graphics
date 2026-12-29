# Standalone replay limitations

This file describes the original fixture backend only. See [the native Reims roadmap](WSM.md) for live rendering.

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
