// SPDX-License-Identifier: GPL-3.0-or-later
// Native end of the headless Reims wire-v3 blit device. No shader compiler.
#define INITGUID
#include "device.hpp"
#include "reims_vgpu.h"
#include <memory>

using Raise = void (*)(void*, uint32_t);
struct Rings;
struct RvgGraphicsDevice {
    md::Device gpu{""}; // DXCore restricts selection to hardware adapters.
    Rings* rings = nullptr;
    bool failed = false;
};
extern "C" {
Rings* rings_create(RvgGraphicsDevice*, Raise, void*, const char*);
void* rings_region(const Rings*, uint64_t*);
uint32_t rings_read(const Rings*, uint64_t);
void rings_write(const Rings*, uint64_t, uint32_t);
bool rings_quiesce(const Rings*);
}
// gpu-host is a one-device process; the device and its callbacks live until _exit.
static RvgGraphicsDevice* active = nullptr;

extern "C" RvgStatus rvg_graphics_device_create(const RvgGraphicsDeviceConfig* c,
                                                RvgGraphicsDevice** out) {
    if (!out || !c || c->struct_size < sizeof *c || !c->callbacks ||
        c->callbacks->struct_size < sizeof *c->callbacks || !c->callbacks->raise_interrupt)
        return RVG_ERR_INVALID_ARGUMENT;
    *out = nullptr;
    if (active || c->window || c->memory_map)
        return RVG_ERR_UNSUPPORTED;
    try {
        auto d = std::make_unique<RvgGraphicsDevice>();
        std::string name = "Reims D3D12 / " + d->gpu.name;
        d->rings = rings_create(d.get(), c->callbacks->raise_interrupt, c->callbacks->ctx, name.c_str());
        if (!d->rings)
            return RVG_ERR_HOST_RESOURCES;
        std::fprintf(stderr, "reims-d3d12: adapter=%s hardware=1 backend=DXCore/D3D12\n",
                     d->gpu.name.c_str());
        *out = active = d.release();
        return RVG_OK;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "reims-d3d12: create: %s\n", e.what());
        return RVG_ERR_GPU;
    }
}
extern "C" void* rvg_graphics_device_region(const RvgGraphicsDevice* d, uint64_t* n) {
    return rings_region(d->rings, n);
}
extern "C" uint32_t rvg_graphics_device_mmio_read(RvgGraphicsDevice* d, uint64_t offset) {
    return rings_read(d->rings, offset);
}
extern "C" void rvg_graphics_device_mmio_write_taking(RvgGraphicsDevice* d, uint64_t offset, uint32_t v) {
    rings_write(d->rings, offset, v);
}
extern "C" bool rvg_quiesce_for_exit(uint64_t) {
    return !active || rings_quiesce(active->rings);
}
extern "C" void rvg_android_set_native_window(void*) {} // Never accepts a window in create.
extern "C" RvgStatus rvg_graphics_device_heap_texture_size(const RvgGraphicsDevice*, const uint8_t*,
                                                           size_t, uint8_t*, size_t) {
    return RVG_ERR_UNSUPPORTED;
}

using Heap = Microsoft::WRL::ComPtr<ID3D12DescriptorHeap>;
static Heap descriptor(md::Device& g, bool visible) {
    D3D12_DESCRIPTOR_HEAP_DESC desc{};
    desc.Type = D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV;
    desc.NumDescriptors = 1;
    if (visible)
        desc.Flags = D3D12_DESCRIPTOR_HEAP_FLAG_SHADER_VISIBLE;
    Heap heap;
    md::check(g.gpu->CreateDescriptorHeap(&desc, IID_PPV_ARGS(&heap)), "UAV heap");
    return heap;
}

// The Rust queue serializes calls. Fill is executed by a GPU UAV clear, not a CPU
// memset. Only the requested bytes leave the private, word-rounded scratch buffer.
extern "C" bool d3d_blit(RvgGraphicsDevice* d, const uint8_t* src, uint8_t byte, uint8_t* dst,
                         size_t n) noexcept {
    if (d->failed || !dst || !n || n > (256u << 20))
        return false;
    try {
        auto& g = d->gpu;
        md::PSO none;
        auto target = g.buffer((n + 3) & ~size_t(3), D3D12_HEAP_TYPE_DEFAULT);
        auto readback = g.buffer(n, D3D12_HEAP_TYPE_READBACK);
        md::Resource upload;
        Heap cpu, visible;
        auto state = D3D12_RESOURCE_STATE_UNORDERED_ACCESS;
        g.begin(none);
        if (src) {
            upload = g.buffer(n, D3D12_HEAP_TYPE_UPLOAD);
            g.upload(upload, src, n);
            g.barrier(target, state, D3D12_RESOURCE_STATE_COPY_DEST);
            state = D3D12_RESOURCE_STATE_COPY_DEST;
            g.list->CopyBufferRegion(target.Get(), 0, upload.Get(), 0, n);
        } else {
            cpu = descriptor(g, false);
            visible = descriptor(g, true);
            D3D12_UNORDERED_ACCESS_VIEW_DESC u{};
            u.ViewDimension = D3D12_UAV_DIMENSION_BUFFER;
            u.Format = DXGI_FORMAT_R32_TYPELESS;
            u.Buffer.NumElements = UINT((n + 3) / 4);
            u.Buffer.Flags = D3D12_BUFFER_UAV_FLAG_RAW;
            auto handle = cpu->GetCPUDescriptorHandleForHeapStart();
            g.gpu->CreateUnorderedAccessView(target.Get(), nullptr, &u, handle);
            g.gpu->CopyDescriptorsSimple(1, visible->GetCPUDescriptorHandleForHeapStart(), handle,
                                         D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV);
            ID3D12DescriptorHeap* heaps[] = {visible.Get()};
            g.list->SetDescriptorHeaps(1, heaps);
            const UINT word = 0x01010101u * byte;
            const UINT pattern[] = {word, word, word, word};
            g.list->ClearUnorderedAccessViewUint(visible->GetGPUDescriptorHandleForHeapStart(), handle,
                                                 target.Get(), pattern, 0, nullptr);
        }
        g.barrier(target, state, D3D12_RESOURCE_STATE_COPY_SOURCE);
        g.list->CopyBufferRegion(readback.Get(), 0, target.Get(), 0, n);
        auto ticks = g.totalTicks;
        g.commit(); // ExecuteCommandLists, signal, bounded fence wait, removal check.
        g.download(readback, dst, n);
        std::fprintf(
            stderr,
            "reims-d3d12: op=%s bytes=%zu first=0x%02x fence=%llu completed=%llu gpu_ticks=%llu\n",
            src ? "CopyBufferRegion" : "ClearUnorderedAccessViewUint", n, dst[0],
            (unsigned long long)g.serial, (unsigned long long)g.fence->GetCompletedValue(),
            (unsigned long long)(g.totalTicks - ticks));
        return true;
    } catch (const std::exception& e) {
        d->failed = true;
        std::fprintf(stderr, "reims-d3d12: blit failed: %s\n", e.what());
        return false;
    }
}
