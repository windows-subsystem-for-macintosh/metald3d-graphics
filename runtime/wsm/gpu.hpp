// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "../multipass.hpp"
#include "guest.hpp"
#include "scheduling.hpp"
#include "transfer.hpp"
#include <memory>
#include <deque>
#include <tuple>
namespace wsm {
using namespace md;
static constexpr unsigned batchLimit = 96;
static constexpr unsigned uploadCap = 48 << 20, readCap = 16 << 20;
static constexpr unsigned bindings = 8;
struct Mapped {
    Resource memory;
    uint8_t* base{};
    Mapped(Device& d, unsigned size, D3D12_HEAP_TYPE type) : memory(d.buffer(size, type)) {
        D3D12_RANGE read{0, type == D3D12_HEAP_TYPE_UPLOAD ? 0 : size};
        check(memory->Map(0, &read, reinterpret_cast<void**>(&base)), "persistent map");
    }
    ~Mapped() {
        if (base)
            memory->Unmap(0, nullptr);
    }
};
struct Image {
    Resource res;
    D3D12_RESOURCE_STATES state = D3D12_RESOURCE_STATE_COPY_DEST;
    uint32_t w = 0, h = 0, format = 0, levels = 0;
    size_t used = 0;
    bool target = false;
    uintptr_t lastInput = 0;
    std::vector<uint8_t> memo;
    size_t bytes = 0;
    void transition(Device& gpu, D3D12_RESOURCE_STATES next) {
        if (next != state) {
            gpu.barrier(res, state, next);
            state = next;
        }
    }
};
inline D3D12_BLEND factor(unsigned x, bool alpha) {
    switch (x) {
    case 1:
        return D3D12_BLEND_ONE;
    case 17:
        return D3D12_BLEND_ZERO;
    case 3:
        return D3D12_BLEND_SRC_ALPHA;
    case 19:
        return D3D12_BLEND_INV_SRC_ALPHA;
    case 4:
        return D3D12_BLEND_DEST_ALPHA;
    case 20:
        return D3D12_BLEND_INV_DEST_ALPHA;
    case 2:
        return alpha ? D3D12_BLEND_SRC_ALPHA : D3D12_BLEND_SRC_COLOR;
    case 18:
        return alpha ? D3D12_BLEND_INV_SRC_ALPHA : D3D12_BLEND_INV_SRC_COLOR;
    case 5:
        return alpha ? D3D12_BLEND_DEST_ALPHA : D3D12_BLEND_DEST_COLOR;
    case 21:
        return alpha ? D3D12_BLEND_INV_DEST_ALPHA : D3D12_BLEND_INV_DEST_COLOR;
    }
    return D3D12_BLEND(0);
}
inline D3D12_TEXTURE_ADDRESS_MODE address(unsigned x) {
    switch (x) {
    case 0:
        return D3D12_TEXTURE_ADDRESS_MODE_WRAP;
    case 2:
        return D3D12_TEXTURE_ADDRESS_MODE_CLAMP;
    case 3:
        return D3D12_TEXTURE_ADDRESS_MODE_BORDER;
    case 4:
        return D3D12_TEXTURE_ADDRESS_MODE_MIRROR;
    default:
        return D3D12_TEXTURE_ADDRESS_MODE(0);
    }
}
inline unsigned components(const md_image& im) {
    unsigned mapping = 1 << 12;
    for (unsigned j = 0; j < 4; j++) {
        unsigned channel = (im.swizzle >> (j * 3)) & 7;
        if (channel > 5)
            return 0;
        if (im.format == 65 && channel < 4)
            channel = channel == 3 ? 0 : 4;
        if (im.format == 10001 && channel < 4)
            channel = channel == 3 ? 1 : 0;
        mapping |= channel << (j * 3);
    }
    return mapping;
}
inline unsigned stored_format(unsigned f) {
    return f == 65 ? 61 : f == 10001 ? 49 : f;
}
inline int validate_draw(const Draw& d) {
    const auto& a = d.meta;
    const auto& b = a.blend;
    if (b.enabled && (b.op || b.aop || !factor(b.src, false) || !factor(b.dst, false) ||
                      !factor(b.asrc, true) || !factor(b.adst, true)))
        return 31;
    if (a.cull > 2 || a.primitive < 4 || a.primitive > 5 || a.layer)
        return 32;
    if (align(a.width * 4, 256) * a.height > readCap ||
        d.bytes + (size_t)align(a.width * 4, 256) * a.height > uploadCap)
        return 33;
    for (unsigned i = 0; i < 7; i++) {
        const auto& im = d.material.textures[i];
        if (!im.base)
            continue;
        if (!components(im) || !address(im.wrap_s) || !address(im.wrap_t) || im.min_filter > 1 ||
            im.mag_filter > 1 || im.mip_filter > 2)
            return 34;
        if (!std::isfinite(im.lod_bias) || im.lod_bias < -16.f || im.lod_bias > 15.99f)
            return 35;
    }
    return 0;
}

struct GPU {
    Device device{"Adreno"};
    Heap rtv{device, D3D12_DESCRIPTOR_HEAP_TYPE_RTV, batchLimit};
    Heap views{device, D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV, bindings * batchLimit};
    Heap samplers{device, D3D12_DESCRIPTOR_HEAP_TYPE_SAMPLER, bindings * batchLimit};
    Mapped upload{device, uploadCap, D3D12_HEAP_TYPE_UPLOAD};
    Mapped readback{device, readCap, D3D12_HEAP_TYPE_READBACK};
    ComPtr<ID3D12RootSignature> root;
    std::string dir;
    using Key = std::tuple<std::string, std::string, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t,
                           uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t>;
    std::map<Key, PSO> pipelines;
    std::map<std::string, std::unique_ptr<Shader>> shaders;
    std::deque<Image> pool;
    size_t cycle = 0, offset = 0;
    uint64_t reused = 0, refresh = 0, links = 0;
    std::vector<std::pair<Produced, Image*>> resident;
    Image* current(const md_image& v, unsigned mip) {
        for (const auto& x : resident)
            if (x.first.matches(v, mip))
                return x.second;
        return nullptr;
    }
    bool consumed(const md_input& s, const std::vector<Draw>& draws, size_t index) {
        const auto target = described(s);
        for (; index < draws.size(); ++index)
            for (const auto& v : draws[index].material.textures)
                if (v.base)
                    for (unsigned j = 0; j < v.mip_count; j++)
                        if (target.matches(v, j))
                            return true;
        return false;
    }
    unsigned row = 0;
    uint64_t trimmed = 0;
    unsigned left = 0, top = 0, right = 0, bottom = 0;
    struct Return {
        uint8_t* dst;
        unsigned pitch, rowPitch, width, height, offset;
    };
    std::vector<Return> returns;
    unsigned outOffset = 0;
    size_t totalRead = 0;
    void bounds(const std::vector<Draw>& draws, size_t first, size_t end) {
        left = top = UINT32_MAX;
        right = bottom = 0;
        for (size_t index = first; index < end; ++index) {
            const auto& draw = draws[index];
            const auto& s = draw.meta;
            auto r = clip_of(draw);
            trimmed +=
                uint64_t(s.right - s.left) * (s.bottom - s.top) - uint64_t(r.r - r.l) * (r.b - r.t);
            left = std::min(left, r.l);
            right = std::max(right, r.r);
            top = std::min(top, r.t);
            bottom = std::max(bottom, r.b);
            // Sampling via a regular SRV may address arbitrary texels.
            if (draw.linked) {
                left = top = 0;
                right = s.width;
                bottom = s.height;
                break;
            }
        }
        row = align((right - left) * 4, 256);
    }
    size_t transferred() const {
        return size_t(row) * (bottom - top);
    }
    const uint8_t* result(unsigned y) const {
        return readback.base + size_t(y - top) * row;
    }
    void target_in(Image& texture, const md_input& i) {
        const unsigned w = right - left, h = bottom - top;
        auto start = reserve(transferred());
        const auto* region = i.target + size_t(top) * i.pitch + left * 4;
        auto* dst = upload.base + start;
        if (row == w * 4 && row == i.pitch)
            memcpy(dst, region, transferred());
        else
            for (unsigned y = 0; y < h; y++)
                memcpy(dst + size_t(y) * row, region + size_t(y) * i.pitch, w * 4);
        texture.transition(device, D3D12_RESOURCE_STATE_COPY_DEST);
        D3D12_TEXTURE_COPY_LOCATION from{}, image{};
        from.Type = D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT;
        from.pResource = upload.memory.Get();
        from.PlacedFootprint.Offset = start;
        from.PlacedFootprint.Footprint = {DXGI_FORMAT(i.format), w, h, 1, row};
        image.Type = D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX;
        image.pResource = texture.res.Get();
        device.list->CopyTextureRegion(&image, left, top, 0, &from, nullptr);
    }
    void target_out(Image& texture) {
        texture.transition(device, D3D12_RESOURCE_STATE_COPY_SOURCE);
        D3D12_TEXTURE_COPY_LOCATION dst{}, image{};
        dst.Type = D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT;
        dst.pResource = readback.memory.Get();
        dst.PlacedFootprint.Offset = outOffset;
        dst.PlacedFootprint.Footprint = {DXGI_FORMAT(texture.format), right - left, bottom - top, 1, row};
        image.Type = D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX;
        image.pResource = texture.res.Get();
        D3D12_BOX box{left, top, 0, right, bottom, 1};
        device.list->CopyTextureRegion(&dst, 0, 0, 0, &image, &box);
    }

    bool submitted = false;
    explicit GPU(const std::string& path) : dir(path) {
        D3D12_DESCRIPTOR_RANGE range[2] = {{D3D12_DESCRIPTOR_RANGE_TYPE_SRV, bindings, 0, 0, 0},
                                           {D3D12_DESCRIPTOR_RANGE_TYPE_SAMPLER, bindings, 0, 0, 0}};
        D3D12_ROOT_PARAMETER p[5]{};
        for (unsigned i = 0; i < 2; i++) {
            p[i].ParameterType = D3D12_ROOT_PARAMETER_TYPE_CBV;
            p[i].ShaderVisibility = i ? D3D12_SHADER_VISIBILITY_PIXEL : D3D12_SHADER_VISIBILITY_VERTEX;
            p[3 + i].ParameterType = D3D12_ROOT_PARAMETER_TYPE_DESCRIPTOR_TABLE;
            p[3 + i].DescriptorTable = {1, &range[i]};
            p[3 + i].ShaderVisibility = D3D12_SHADER_VISIBILITY_PIXEL;
        }
        p[2].ParameterType = D3D12_ROOT_PARAMETER_TYPE_SRV;
        p[2].Descriptor.ShaderRegister = 8;
        p[2].ShaderVisibility = D3D12_SHADER_VISIBILITY_VERTEX;
        root = device.root(p, 5);
        fprintf(stderr, "md3d adapter=%s hardware=1 timestamp_hz=%llu\n", device.name.c_str(),
                (unsigned long long)device.frequency);
    }
    Shader& shader(const std::string& name) {
        auto& v = shaders[name];
        if (!v)
            v = std::make_unique<Shader>(dir, name);
        return *v;
    }
    PSO& pipeline(const Draw& c) {
        auto& i = c.meta;
        const auto& b = i.blend;
        Key key = {c.vs->key, c.ps->key, i.format, i.cull, i.ccw, b.enabled, b.src,
                   b.dst,     b.op,      b.asrc,   b.adst, b.aop, b.mask};
        auto it = pipelines.find(key);
        if (it != pipelines.end())
            return it->second;
        if (pipelines.size() >= 1024)
            throw std::runtime_error("pipeline cache full");
        auto pd = raster(root.Get(), shader(c.vs->key), shader(c.ps->key), DXGI_FORMAT(i.format));
        auto& blend = pd.BlendState.RenderTarget[0];
        blend.RenderTargetWriteMask = BYTE(b.mask);
        if (b.enabled) {
            blend.BlendEnable = TRUE;
            blend.SrcBlend = factor(b.src, false);
            blend.DestBlend = factor(b.dst, false);
            blend.SrcBlendAlpha = factor(b.asrc, true);
            blend.DestBlendAlpha = factor(b.adst, true);
        }
        pd.RasterizerState.CullMode = i.cull == 1   ? D3D12_CULL_MODE_FRONT
                                      : i.cull == 2 ? D3D12_CULL_MODE_BACK
                                                    : D3D12_CULL_MODE_NONE;
        pd.RasterizerState.FrontCounterClockwise = !i.ccw;
        PSO p;
        check(device.gpu->CreateGraphicsPipelineState(&pd, IID_PPV_ARGS(&p)), "guest PSO");
        return pipelines.emplace(key, std::move(p)).first->second;
    }
    Image& obtain(unsigned w, unsigned h, unsigned fmt, unsigned levels = 1, bool target = false,
                  uintptr_t key = 0) {
        // Pointer identity is only a lookup hint; a hit also requires exact
        // comparison of all texel bytes. A recycled pointer is not a generation.
        if (key)
            for (auto& p : pool) {
                if (p.used != cycle && p.lastInput == key && p.w == w && p.h == h && p.format == fmt &&
                    p.levels == levels && !p.target) {
                    p.used = cycle;
                    return p;
                }
            }
        for (auto& p : pool) {
            if (p.used == cycle || p.w != w || p.h != h || p.format != fmt || p.levels != levels)
                continue;
            if (p.target != target)
                continue;
            if (!key) {
                p.memo.clear();
                p.lastInput = 0;
            }
            p.used = cycle;
            return p;
        }
        D3D12_RESOURCE_DESC desc{};
        desc.Dimension = D3D12_RESOURCE_DIMENSION_TEXTURE2D;
        desc.Width = w;
        desc.Height = h;
        desc.Format = DXGI_FORMAT(fmt);
        desc.SampleDesc.Count = desc.DepthOrArraySize = 1;
        desc.MipLevels = UINT16(levels);
        desc.Flags = target ? D3D12_RESOURCE_FLAG_ALLOW_RENDER_TARGET : D3D12_RESOURCE_FLAG_NONE;
        Image p;
        p.used = cycle;
        p.w = w;
        p.h = h;
        p.format = fmt;
        p.levels = levels;
        p.target = target;
        p.bytes = size_t(w) * h * bpp(fmt) * (levels > 1 ? 2u : 1u);
        p.res = device.resource(desc, D3D12_HEAP_TYPE_DEFAULT, p.state);
        pool.push_back(std::move(p));
        return pool.back();
    }
    size_t reserve(size_t n) {
        const size_t start = (offset + 511) & ~size_t(511);
        if (start > uploadCap || n > uploadCap - start)
            throw std::runtime_error("upload bounds");
        offset = start + n;
        return start;
    }
    void pixels(Image& dst, const uint8_t* base, unsigned pitch, unsigned level = 0) {
        unsigned w = std::max(1u, dst.w >> level), h = std::max(1u, dst.h >> level);
        unsigned bytes = w * bpp(dst.format), aligned = align(bytes, 256);
        auto start = reserve(size_t(aligned) * h);
        if (!base || pitch < bytes)
            throw std::runtime_error("pitch");
        auto* to = upload.base + start;
        if (bytes == pitch && pitch == aligned)
            memcpy(to, base, size_t(h) * bytes);
        else
            for (unsigned y = 0; y < h; y++)
                memcpy(to + size_t(y) * aligned, base + size_t(y) * pitch, bytes);
        dst.transition(device, D3D12_RESOURCE_STATE_COPY_DEST);
        D3D12_TEXTURE_COPY_LOCATION from{}, image{};
        from.Type = D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT;
        from.pResource = upload.memory.Get();
        from.PlacedFootprint.Offset = start;
        from.PlacedFootprint.Footprint = {DXGI_FORMAT(dst.format), w, h, 1, aligned};
        image.Type = D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX;
        image.pResource = dst.res.Get();
        image.SubresourceIndex = level;
        device.list->CopyTextureRegion(&image, 0, 0, 0, &from, nullptr);
    }
    D3D12_GPU_VIRTUAL_ADDRESS bytes(const void* data, size_t size) {
        auto start = reserve(size);
        memcpy(upload.base + start, data, size);
        return upload.memory->GetGPUVirtualAddress() + start;
    }
    void descriptor(unsigned slot, Image* tex, const md_image& im) {
        D3D12_SHADER_RESOURCE_VIEW_DESC v{};
        v.Format = tex ? DXGI_FORMAT(tex->format) : DXGI_FORMAT_R8G8B8A8_UNORM;
        v.ViewDimension = D3D12_SRV_DIMENSION_TEXTURE2D;
        v.Shader4ComponentMapping = im.base ? components(im) : D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;
        v.Texture2D.MipLevels = tex ? tex->levels : 1;
        device.gpu->CreateShaderResourceView(tex ? tex->res.Get() : nullptr, &v, views.cpu(slot));
        D3D12_SAMPLER_DESC s{};
        s.Filter = D3D12_FILTER((im.min_filter ? 16 : 0) | (im.mag_filter ? 4 : 0) |
                                (im.mip_filter == 1 ? 1 : 0));
        s.AddressU = address(im.wrap_s);
        s.AddressV = address(im.wrap_t);
        s.AddressW = D3D12_TEXTURE_ADDRESS_MODE_CLAMP;
        s.MaxAnisotropy = std::max(1u, im.anisotropy);
        if (s.MaxAnisotropy > 1)
            s.Filter = D3D12_FILTER_ANISOTROPIC;
        memcpy(s.BorderColor, im.border, 16);
        s.ComparisonFunc = D3D12_COMPARISON_FUNC_ALWAYS;
        s.MinLOD = im.mip_filter == 2 ? 0.f : im.min_lod;
        s.MaxLOD = im.mip_filter == 2 ? 0.f : std::max(s.MinLOD, im.max_lod);
        s.MipLODBias = im.lod_bias;
        device.gpu->CreateSampler(&s, samplers.cpu(slot));
    }
    struct Seen {
        const md_image* view;
        Image* texture;
    };
    Image& source(const md_image& v, std::vector<Seen>& cache) {
        if (v.mip_count == 1) {
            if (auto* from = current(v, 0)) {
                from->transition(device, D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE);
                ++links;
                return *from;
            }
        }
        for (auto& item : cache) {
            const md_image& old = *item.view;
            if (v.base == old.base && v.width == old.width && v.height == old.height &&
                v.format == old.format && v.mip_count == old.mip_count &&
                !memcmp(v.stride, old.stride, sizeof(v.stride)) &&
                !memcmp(v.offset, old.offset, sizeof(v.offset)))
                return *item.texture;
        }
        const auto key = reinterpret_cast<uintptr_t>(v.base);
        Image& t = obtain(v.width, v.height, stored_format(v.format), v.mip_count, false, key);
        t.lastInput = key;
        const auto size = span(v);
        bool fromGpu = false;
        for (unsigned j = 0; j < v.mip_count; j++)
            if (current(v, j))
                fromGpu = true;
        if (fromGpu)
            t.memo.clear();
        const bool remember = !fromGpu && size >= 96 * 1024 && size < 10 * 1024 * 1024;
        const bool cached = remember && t.memo.size() == size;
        if (remember && !cached)
            t.memo.resize(size);
        unsigned start = 0;
        for (unsigned j = 0; j < v.mip_count; j++) {
            if (auto* from = current(v, j)) {
                from->transition(device, D3D12_RESOURCE_STATE_COPY_SOURCE);
                t.transition(device, D3D12_RESOURCE_STATE_COPY_DEST);
                D3D12_TEXTURE_COPY_LOCATION source{}, target{};
                source.pResource = from->res.Get();
                target.pResource = t.res.Get();
                source.Type = target.Type = D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX;
                target.SubresourceIndex = j;
                device.list->CopyTextureRegion(&target, 0, 0, 0, &source, nullptr);
                ++links;
                continue;
            }
            const auto* data = v.base + v.offset[j];
            unsigned rowSize = std::max(1u, v.width >> j) * bpp(v.format);
            unsigned height = std::max(1u, v.height >> j);
            bool match = cached;
            if (remember) {
                auto* dst = t.memo.data() + start;
                if (cached) {
                    if (rowSize == v.stride[j])
                        match = !std::memcmp(dst, data, size_t(height) * rowSize);
                    else
                        for (unsigned y = 0; y < height; y++) {
                            if (std::memcmp(dst + size_t(y) * rowSize, data + size_t(y) * v.stride[j],
                                            rowSize)) {
                                match = false;
                                break;
                            }
                        }
                }
                if (!match) {
                    if (rowSize == v.stride[j])
                        std::memcpy(dst, data, size_t(height) * rowSize);
                    else
                        for (unsigned y = 0; y < height; y++)
                            std::memcpy(dst + size_t(y) * rowSize, data + size_t(y) * v.stride[j],
                                        rowSize);
                    data = dst;
                }
                start += rowSize * height;
            }
            if (!match) {
                pixels(t, data, remember ? rowSize : v.stride[j], j);
                refresh += rowSize * height;
            } else
                reused += rowSize * height;
        }
        t.transition(device, D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE);
        cache.push_back({&v, &t});
        return t;
    }
    void render(const std::vector<Draw>& draws) {
        if (draws.empty() || draws.size() > batchLimit)
            throw std::runtime_error("invalid batch");
        ++cycle;
        offset = 0;
        // Entries are reused only after a fence and an exact texel comparison.
        // Virtual addresses alone do not identify an allocation.
        size_t usedBytes = 0;
        for (auto& p : pool)
            usedBytes += p.bytes + p.memo.size();
        if (pool.size() > 128 || cycle % 64 == 0 || usedBytes > (100u << 20)) {
            auto keep = [&](const Image& p) {
                return p.used + (usedBytes > (100u << 20) ? 1 : 12) < cycle;
            };
            pool.erase(std::remove_if(pool.begin(), pool.end(), keep), pool.end());
        }
        std::vector<Seen> cache;
        resident.clear();
        returns.clear();
        outOffset = 0;
        totalRead = 0;
        device.begin(pipeline(draws.front()));
        auto* list = device.list.Get();
        ID3D12DescriptorHeap* heaps[] = {views.h.Get(), samplers.h.Get()};
        list->SetDescriptorHeaps(2, heaps);
        list->SetGraphicsRootSignature(root.Get());
        for (size_t first = 0; first < draws.size();) {
            size_t end = first + 1;
            const auto& t = draws[first].meta;
            while (end < draws.size() && same(t, draws[end].meta))
                ++end;
            const auto w = t.width, h = t.height;
            bounds(draws, first, end);
            const bool hasReader = consumed(t, draws, end);
            if (hasReader) {
                left = top = 0;
                right = w;
                bottom = h;
                row = align(w * 4, 256);
            }
            auto& dst = obtain(w, h, t.format, 1, true);
            auto cpu = rtv.cpu(unsigned(returns.size()));
            device.gpu->CreateRenderTargetView(dst.res.Get(), nullptr, cpu);
            // Unmodified pixels, including outside a scissor, come from this pass's
            // actual target. Only skip the upload for an exact full-target clear.
            bool cleared = t.attachment_first && t.load_op == 1 && !t.area[0] && !t.area[1] &&
                           t.area[2] == w && t.area[3] == h;
            if (!cleared) {
                auto src = t;
                if (!draws[first].prior.empty()) {
                    src.target = const_cast<uint8_t*>(draws[first].prior.data());
                    src.pitch = 4 * src.width;
                }
                target_in(dst, src);
            }
            dst.transition(device, D3D12_RESOURCE_STATE_RENDER_TARGET);
            if (cleared)
                list->ClearRenderTargetView(cpu, t.clear_value, 0, nullptr);
            unsigned off = unsigned(first) * bindings;
            for (size_t index = first; index < end; index++) {
                const Draw& draw = draws[index];
                const auto& s = draw.meta;
                if (s.target != t.target || s.format != t.format || s.width != w || s.height != h)
                    throw std::runtime_error("batch target changed");
                Image* snapshot = nullptr;
                if (draw.linked || draw.material.previous) {
                    snapshot = &obtain(w, h, t.format, 1);
                    dst.transition(device, D3D12_RESOURCE_STATE_COPY_SOURCE);
                    snapshot->transition(device, D3D12_RESOURCE_STATE_COPY_DEST);
                    list->CopyResource(snapshot->res.Get(), dst.res.Get());
                    snapshot->transition(device, D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE);
                    dst.transition(device, D3D12_RESOURCE_STATE_RENDER_TARGET);
                }
                for (unsigned j = 0; j < bindings; j++) {
                    const auto& im = draw.material.textures[j];
                    if (j == 7) {
                        descriptor(off + j, draw.material.previous ? snapshot : nullptr, md_image{});
                        continue;
                    }
                    Image* obj = !im.base ? nullptr : im.base == s.target ? snapshot : &source(im, cache);
                    descriptor(off + j, obj, im);
                }
                list->SetPipelineState(pipeline(draw).Get());
                list->SetGraphicsRootConstantBufferView(
                    0, bytes(draw.material.constants[0], draw.vs->extent * 16));
                list->SetGraphicsRootConstantBufferView(
                    1, bytes(draw.material.constants[1], draw.ps->extent * 16));
                list->SetGraphicsRootShaderResourceView(
                    2, bytes(draw.vertices.data(), draw.vertices.size() * sizeof(float)));
                list->SetGraphicsRootDescriptorTable(3, views.gpu(off));
                list->SetGraphicsRootDescriptorTable(4, samplers.gpu(off));
                const float sy = std::fabs(s.scale[1]);
                D3D12_VIEWPORT vp{
                    s.translate[0] - s.scale[0], s.translate[1] - sy, s.scale[0] * 2, sy * 2, 0, 1};
                D3D12_RECT rect{LONG(s.left), LONG(s.top), LONG(s.right), LONG(s.bottom)};
                list->RSSetViewports(1, &vp);
                list->RSSetScissorRects(1, &rect);
                list->OMSetRenderTargets(1, &cpu, FALSE, nullptr);
                list->IASetPrimitiveTopology(s.primitive == 4 ? D3D_PRIMITIVE_TOPOLOGY_TRIANGLELIST
                                                              : D3D_PRIMITIVE_TOPOLOGY_TRIANGLESTRIP);
                list->DrawInstanced(s.count, 1, 0, 0);
                off += bindings;
            }
            dst.transition(device, D3D12_RESOURCE_STATE_COPY_SOURCE);
            const auto bytes = transferred();
            if (outOffset + bytes > readCap)
                throw std::runtime_error("readback bounds");
            target_out(dst);
            if (hasReader)
                resident.emplace_back(described(t), &dst);
            returns.push_back({t.target + size_t(top) * t.pitch + 4 * left, t.pitch, row,
                               (right - left) * 4, bottom - top, outOffset});
            outOffset += align(unsigned(bytes), 512);
            totalRead += bytes;
            first = end;
        }
        submitted = true;
        device.commit();
        submitted = false;
    }
    void write() {
        for (auto& out : returns) {
            const auto* src = readback.base + out.offset;
            if (out.rowPitch == out.pitch && out.rowPitch == out.width)
                memcpy(out.dst, src, size_t(out.width) * out.height);
            else
                for (unsigned y = 0; y < out.height; y++)
                    memcpy(out.dst + size_t(y) * out.pitch, src + size_t(y) * out.rowPitch, out.width);
        }
    }
};
} // namespace wsm
