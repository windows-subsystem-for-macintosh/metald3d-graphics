// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "device.hpp"
#include <cmath>

namespace md {
struct Heap {
    ComPtr<ID3D12DescriptorHeap> h;
    UINT step;
    unsigned size;
    Heap(Device& d, D3D12_DESCRIPTOR_HEAP_TYPE type, unsigned count) : size(count) {
        D3D12_DESCRIPTOR_HEAP_DESC hd{type, count,
                                      type == D3D12_DESCRIPTOR_HEAP_TYPE_RTV
                                          ? D3D12_DESCRIPTOR_HEAP_FLAG_NONE
                                          : D3D12_DESCRIPTOR_HEAP_FLAG_SHADER_VISIBLE,
                                      0};
        check(d.gpu->CreateDescriptorHeap(&hd, IID_PPV_ARGS(&h)), "descriptor heap");
        step = d.gpu->GetDescriptorHandleIncrementSize(type);
    }
    D3D12_CPU_DESCRIPTOR_HANDLE cpu(unsigned i) const {
        if (i >= size)
            throw std::out_of_range("CPU descriptor");
        auto x = h->GetCPUDescriptorHandleForHeapStart();
        x.ptr += i * step;
        return x;
    }
    D3D12_GPU_DESCRIPTOR_HANDLE gpu(unsigned i) const {
        if (i >= size)
            throw std::out_of_range("GPU descriptor");
        auto x = h->GetGPUDescriptorHandleForHeapStart();
        x.ptr += i * step;
        return x;
    }
    void bind(Device& d) const {
        ID3D12DescriptorHeap* heaps[] = {h.Get()};
        d.list->SetDescriptorHeaps(1, heaps);
    }
};

inline Resource texture(Device& d, UINT w, UINT h, DXGI_FORMAT fmt, D3D12_RESOURCE_FLAGS flags,
                        D3D12_RESOURCE_STATES state, UINT samples = 1) {
    D3D12_RESOURCE_DESC tex{};
    tex.Dimension = D3D12_RESOURCE_DIMENSION_TEXTURE2D;
    tex.Width = w;
    tex.Height = h;
    tex.DepthOrArraySize = tex.MipLevels = 1;
    tex.Format = fmt;
    tex.Flags = flags;
    tex.SampleDesc.Count = samples;
    return d.resource(tex, D3D12_HEAP_TYPE_DEFAULT, state);
}

inline void copy_texture(Device& d, Resource& source, Resource& target, UINT width, UINT height,
                         DXGI_FORMAT fmt, UINT pitch, bool to_buffer) {
    D3D12_TEXTURE_COPY_LOCATION image{}, buf{};
    image.Type = D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX;
    image.pResource = source.Get();
    buf.Type = D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT;
    buf.pResource = target.Get();
    buf.PlacedFootprint.Footprint = {fmt, width, height, 1, pitch};
    if (to_buffer)
        d.list->CopyTextureRegion(&buf, 0, 0, 0, &image, nullptr);
    else
        d.list->CopyTextureRegion(&image, 0, 0, 0, &buf, nullptr);
}

inline void verify_count(const char* name, unsigned n, unsigned bad) {
    std::cout << name << " checked=" << n << " wrong=" << bad << '\n';
    if (bad)
        throw std::runtime_error("readback mismatch");
}

// t1: read-only 2D texture. u2: distinct output texture. u1: raw output buffer.
// No GPU virtual address crosses the ABI. A photo-plane pair is bound as two descriptors.
struct TextureCompute {
    Device& d;
    const std::string& dir;
    ComPtr<ID3D12RootSignature> root;
    Heap heap;
    Resource output, read;
    using RGBA = std::array<float, 4>;
    static constexpr unsigned edge = 256, pixels = edge * edge;
    static constexpr auto fmt = DXGI_FORMAT_R32G32B32A32_FLOAT;
    static constexpr auto uav = D3D12_RESOURCE_STATE_UNORDERED_ACCESS;
    static constexpr auto srv = D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE;
    static constexpr auto copy = D3D12_RESOURCE_STATE_COPY_SOURCE;
    TextureCompute(Device& d, const std::string& dir)
        : d(d), dir(dir), heap(d, D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV, 2) {
        D3D12_DESCRIPTOR_RANGE ranges[2] = {{D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 1, 1, 0, 0},
                                            {D3D12_DESCRIPTOR_RANGE_TYPE_UAV, 1, 2, 0, 1}};
        D3D12_ROOT_PARAMETER params[2]{};
        params[0].ParameterType = D3D12_ROOT_PARAMETER_TYPE_DESCRIPTOR_TABLE;
        params[0].DescriptorTable = {2, ranges};
        params[1].ParameterType = D3D12_ROOT_PARAMETER_TYPE_UAV;
        params[1].Descriptor.ShaderRegister = 1;
        D3D12_STATIC_SAMPLER_DESC samplers[2]{};
        for (unsigned i = 0; i < 2; i++) {
            auto& s = samplers[i];
            s.ShaderRegister = i;
            s.Filter = i ? D3D12_FILTER_MIN_MAG_MIP_LINEAR : D3D12_FILTER_MIN_MAG_MIP_POINT;
            s.AddressU = s.AddressV = s.AddressW = D3D12_TEXTURE_ADDRESS_MODE_CLAMP;
            s.ComparisonFunc = D3D12_COMPARISON_FUNC_ALWAYS;
            s.MaxAnisotropy = 1;
            s.MaxLOD = 0.f;
        }
        root = d.root(params, 2, 0, 2, samplers);
        output = d.buffer(sizeof(RGBA) * pixels, D3D12_HEAP_TYPE_DEFAULT);
        read = d.buffer(sizeof(RGBA) * pixels, D3D12_HEAP_TYPE_READBACK);
    }
    PSO pipeline(const char* name) {
        Shader s(dir, name);
        D3D12_COMPUTE_PIPELINE_STATE_DESC p{};
        p.pRootSignature = root.Get();
        p.CS = s.bytes();
        PSO pso;
        check(d.gpu->CreateComputePipelineState(&p, IID_PPV_ARGS(&pso)), name);
        return pso;
    }
    void dispatch(unsigned x, unsigned y) {
        heap.bind(d);
        d.list->SetComputeRootSignature(root.Get());
        d.list->SetComputeRootDescriptorTable(0, heap.gpu(0));
        d.list->SetComputeRootUnorderedAccessView(1, output->GetGPUVirtualAddress());
        d.list->Dispatch(x, y, 1);
    }
    void capture() {
        d.barrier(output, uav, copy);
        d.list->CopyResource(read.Get(), output.Get());
        d.barrier(output, copy, uav);
    }
    void grid() {
        // RGBA32F checks signed values outside [0,1]; not an XR10 codec test.
        Resource grid = texture(d, edge, edge, fmt, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS, uav);
        auto spare = texture(d, 1, 1, fmt, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS, srv);
        d.gpu->CreateShaderResourceView(spare.Get(), nullptr, heap.cpu(0));
        d.gpu->CreateUnorderedAccessView(grid.Get(), nullptr, nullptr, heap.cpu(1));
        auto write = pipeline("xr_store");
        auto gridRead = d.buffer(sizeof(RGBA) * pixels, D3D12_HEAP_TYPE_READBACK);
        d.begin(write);
        dispatch(edge / 8, edge / 8);
        d.barrier(grid, uav, copy);
        copy_texture(d, grid, gridRead, edge, edge, fmt, edge * sizeof(RGBA), true);
        d.barrier(grid, copy, srv);
        d.barrier(spare, srv, uav);
        d.commit();
        std::vector<RGBA> data(pixels);
        Device::download(gridRead, data.data(), sizeof(RGBA) * pixels);
        unsigned bad = 0;
        for (unsigned i = 0; i < pixels; i++) {
            float f = (int(i) - 32768) / 8192.f;
            bad += data[i] != RGBA{f, f, f, 1};
        }
        verify_count("2D texture write", pixels, bad);
        d.gpu->CreateShaderResourceView(grid.Get(), nullptr, heap.cpu(0));
        d.gpu->CreateUnorderedAccessView(spare.Get(), nullptr, nullptr, heap.cpu(1));
        auto sample = pipeline("xr_sample");
        d.begin(sample);
        dispatch(edge / 8, edge / 8);
        capture();
        d.commit();
        Device::download(read, data.data(), sizeof(RGBA) * pixels);
        bad = 0;
        for (unsigned i = 0; i < pixels; i++) {
            float f = (int(i) - 32768) / 8192.f;
            bad += data[i] != RGBA{f, f, 1, 1};
        }
        verify_count("2D point sample + read", pixels, bad);
        // Exercise independent packed-byte writes with a changing alpha, not just all ones.
        auto init = d.buffer(sizeof(RGBA) * pixels, D3D12_HEAP_TYPE_UPLOAD);
        for (unsigned i = 0; i < pixels; i++)
            data[i][3] = (i % 256) / 256.f;
        Device::upload(init, data.data(), sizeof(RGBA) * pixels);
        auto alpha = pipeline("xr_alpha");
        d.begin(alpha);
        d.barrier(grid, srv, D3D12_RESOURCE_STATE_COPY_DEST);
        copy_texture(d, grid, init, edge, edge, fmt, edge * sizeof(RGBA), false);
        d.barrier(grid, D3D12_RESOURCE_STATE_COPY_DEST, srv);
        dispatch(edge / 8, edge / 8);
        capture();
        d.commit();
        std::vector<uint8_t> packed(pixels);
        Device::download(read, packed.data(), pixels);
        bad = 0;
        for (unsigned i = 0; i < pixels; i++)
            bad += packed[i] != (i % 256) * 255 / 256;
        verify_count("packed alpha", pixels, bad);
    }
    void planes() {
        auto src = texture(d, 2, 1, fmt, D3D12_RESOURCE_FLAG_NONE, D3D12_RESOURCE_STATE_COPY_DEST);
        auto dst = texture(d, 2, 1, fmt, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS, uav);
        auto input = d.buffer(256, D3D12_HEAP_TYPE_UPLOAD);
        auto result = d.buffer(256, D3D12_HEAP_TYPE_READBACK);
        std::array<RGBA, 2> values = {RGBA{1, .25f, 0, 1}, RGBA{0, .75f, .5f, 1}};
        Device::upload(input, values.data(), sizeof values);
        d.gpu->CreateShaderResourceView(src.Get(), nullptr, heap.cpu(0));
        d.gpu->CreateUnorderedAccessView(dst.Get(), nullptr, nullptr, heap.cpu(1));
        auto plane = pipeline("photo_planes");
        d.begin(plane);
        copy_texture(d, src, input, 2, 1, fmt, 256, false);
        d.barrier(src, D3D12_RESOURCE_STATE_COPY_DEST, srv);
        dispatch(2, 1);
        capture();
        d.barrier(dst, uav, copy);
        copy_texture(d, dst, result, 2, 1, fmt, 256, true);
        d.commit();
        std::array<RGBA, 4> data{};
        std::array<RGBA, 2> reverse{};
        Device::download(read, data.data(), sizeof data);
        Device::download(result, reverse.data(), sizeof reverse);
        unsigned bad = 0;
        for (unsigned i = 0; i < 2; i++) {
            bad += reverse[1 - i] != values[i];
            bad += data[2 * i] != values[i];
            bad += data[2 * i + 1] != RGBA{.5f, .5f, .25f, 1};
        }
        verify_count("argument-buffer texture pair + linear sampler", 6, bad);
    }
};
} // namespace md
