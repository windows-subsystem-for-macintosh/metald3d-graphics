# Native Reims D3D12 roadmap / 唯一开发路线

New live Metal functionality belongs in [reims/](../reims/README.md).
Keep the guest driver, ikernel transport, grant ownership and completion protocol.
Translate at the Reims command boundary, not at a Vulkan execution hook. New shader
work targets AIR → HLSL and bindings → DXC → DXIL. The offline translator can test
that compiler; it does not accept live commands or provide a fallback.

## 当前边界

[仲裁与解码](../reims/crates/reims-vgpu-d3d12/src/lib.rs)实现的是
`reims_vgpu_graphics::Host`，不是覆盖完整 Metal API 的 `ApiPlatform`。
[原生提交器](../reims/crates/reims-vgpu-d3d12/native.cpp)只接受物理适配器。
共享缓冲区每次操作都使用暂存资源、等待 D3D12 栅栏并回写授权区域，不是零拷贝。
目前支持同队列栅栏，不支持跨队列同步。

## 后续顺序

1. **已验证：缓冲区 Blit**。真实客体填充、非对齐复制、边界和完成通知。详见[复现步骤](../reims/README.md)。
2. **纹理 Blit**。先验证 buffer ↔ texture，再验证 texture ↔ texture；检查行距、偏移、格式和子资源。
3. **AIR 翻译与计算**。在 Reims 库创建和管线创建时处理真实着色器，绑定资源，验证客体计算读回。
4. **Render**。验证顶点、片元、附件加载与存储、混合及同步。
5. **显示**。按 IOSurface 代次和真实 present 事件合成，在可见窗口验证 WindowServer。

每一步都要有真实客体输入、硬件执行证据和结果比对。未支持的操作必须明确失败。
不新增 Vulkan、Mesa、NIR 或软件光栅化依赖，不将回放、单纯显示或旧桌面结果算作原生后端验收。

[旧桥接文档](WSM-legacy.md)、`legacy/`、`runtime/wsm/` 和旧 Mesa 工具仅供历史对照，不作为备选后端。
