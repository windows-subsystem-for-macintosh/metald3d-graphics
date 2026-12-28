// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#ifdef _WIN32
#define NOMINMAX
#include <windows.h>
#include <wrl/client.h>
#include <dxcore.h>
#include <d3d12.h>
#else
#include <wsl/winadapter.h>
#include <wsl/wrladapter.h>
#include <directx/d3d12.h>
#include <directx/dxcore.h>
#include <dxguids/dxguids.h>
#endif
#include <algorithm>
#include <array>
#include <chrono>
#include <cstdint>
#include <cstring>
#include <cstdio>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <set>
#include <string>
#include <thread>
#include <vector>

namespace md {
using Microsoft::WRL::ComPtr;
using Resource = ComPtr<ID3D12Resource>;
using PSO = ComPtr<ID3D12PipelineState>;

inline void check(HRESULT hr, const char* label) {
    if (FAILED(hr)) {
        char msg[192];
        std::snprintf(msg, sizeof msg, "%s: HRESULT 0x%08x", label, unsigned(hr));
        throw std::runtime_error(msg);
    }
}
struct Shader {
    static inline std::set<std::string> loaded;
    std::vector<char> code;
    Shader(const std::string& dir, const std::string& name) {
        std::ifstream f(dir + "/" + name + ".dxil", std::ios::binary | std::ios::ate);
        const auto n = f.tellg();
        if (n < 32 || n > 16 * 1024 * 1024)
            throw std::runtime_error("missing/invalid DXIL: " + name);
        code.resize(size_t(n));
        f.seekg(0);
        if (!f.read(code.data(), n) || std::memcmp(code.data(), "DXBC", 4))
            throw std::runtime_error("invalid DXIL container: " + name);
        loaded.insert(name);
    }
    D3D12_SHADER_BYTECODE bytes() const {
        return {code.data(), code.size()};
    }
};

// Single queue, one outstanding command list. Not a Metal device emulator.
struct Device {
    ComPtr<ID3D12Device> gpu;
    ComPtr<ID3D12CommandQueue> queue;
    ComPtr<ID3D12CommandAllocator> allocator;
    ComPtr<ID3D12GraphicsCommandList> list;
    ComPtr<ID3D12Fence> fence;
    ComPtr<ID3D12QueryHeap> query;
    Resource timestamps;
    uint64_t serial = 0, frequency = 0, totalTicks = 0;
    std::string name;

    explicit Device(const std::string& filter) {
        ComPtr<IDXCoreAdapterFactory> factory;
        ComPtr<IDXCoreAdapterList> adapters;
        check(DXCoreCreateAdapterFactory(IID_PPV_ARGS(&factory)), "DXCore");
        check(factory->CreateAdapterList(1, &DXCORE_ADAPTER_ATTRIBUTE_D3D12_GRAPHICS,
                                         IID_PPV_ARGS(&adapters)),
              "enumerate");
        for (unsigned i = 0; i < adapters->GetAdapterCount(); i++) {
            ComPtr<IDXCoreAdapter> ad;
            check(adapters->GetAdapter(i, IID_PPV_ARGS(&ad)), "adapter");
            char description[512]{};
            bool hw = false;
            check(ad->GetProperty(DXCoreAdapterProperty::IsHardware, &hw), "IsHardware");
            check(ad->GetProperty(DXCoreAdapterProperty::DriverDescription, sizeof description,
                                  description),
                  "name");
            if (!hw || std::string(description).find(filter) == std::string::npos)
                continue;
            name = description;
            check(D3D12CreateDevice(ad.Get(), D3D_FEATURE_LEVEL_11_0, IID_PPV_ARGS(&gpu)), "device");
            break;
        }
        if (!gpu)
            throw std::runtime_error("no matching physical adapter; software fallback disabled");
        D3D12_FEATURE_DATA_SHADER_MODEL model{D3D_SHADER_MODEL_6_2};
        check(gpu->CheckFeatureSupport(D3D12_FEATURE_SHADER_MODEL, &model, sizeof model), "shader model");
        if (model.HighestShaderModel < D3D_SHADER_MODEL_6_0)
            throw std::runtime_error("need SM6.0");
        D3D12_COMMAND_QUEUE_DESC q{};
        q.Type = D3D12_COMMAND_LIST_TYPE_DIRECT;
        check(gpu->CreateCommandQueue(&q, IID_PPV_ARGS(&queue)), "direct queue");
        check(gpu->CreateCommandAllocator(q.Type, IID_PPV_ARGS(&allocator)), "allocator");
        check(gpu->CreateCommandList(0, q.Type, allocator.Get(), nullptr, IID_PPV_ARGS(&list)),
              "command list");
        check(list->Close(), "initial close");
        check(gpu->CreateFence(0, D3D12_FENCE_FLAG_NONE, IID_PPV_ARGS(&fence)), "fence");
        check(queue->GetTimestampFrequency(&frequency), "timestamp frequency");
        if (!frequency)
            throw std::runtime_error("zero timestamp frequency");
        D3D12_QUERY_HEAP_DESC hd{D3D12_QUERY_HEAP_TYPE_TIMESTAMP, 2, 0};
        check(gpu->CreateQueryHeap(&hd, IID_PPV_ARGS(&query)), "timestamp heap");
        timestamps = buffer(16, D3D12_HEAP_TYPE_READBACK);
        std::cout << "adapter=" << name << " hardware=1 SM_tested=0x" << std::hex
                  << model.HighestShaderModel << std::dec << " frequency_hz=" << frequency << '\n';
    }

    Resource resource(D3D12_RESOURCE_DESC desc, D3D12_HEAP_TYPE type, D3D12_RESOURCE_STATES initial) {
        D3D12_HEAP_PROPERTIES props{};
        props.Type = type;
        props.CreationNodeMask = props.VisibleNodeMask = 1;
        Resource r;
        check(gpu->CreateCommittedResource(&props, D3D12_HEAP_FLAG_NONE, &desc, initial, nullptr,
                                           IID_PPV_ARGS(&r)),
              "resource");
        return r;
    }
    Resource buffer(uint64_t size, D3D12_HEAP_TYPE heap) {
        D3D12_RESOURCE_DESC d{};
        d.Dimension = D3D12_RESOURCE_DIMENSION_BUFFER;
        d.Width = size;
        d.Height = d.SampleDesc.Count = 1;
        d.DepthOrArraySize = d.MipLevels = 1;
        d.Layout = D3D12_TEXTURE_LAYOUT_ROW_MAJOR;
        if (heap == D3D12_HEAP_TYPE_DEFAULT)
            d.Flags = D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS;
        return resource(d, heap,
                        heap == D3D12_HEAP_TYPE_UPLOAD    ? D3D12_RESOURCE_STATE_GENERIC_READ
                        : heap == D3D12_HEAP_TYPE_DEFAULT ? D3D12_RESOURCE_STATE_UNORDERED_ACCESS
                                                          : D3D12_RESOURCE_STATE_COPY_DEST);
    }
    static void upload(Resource& r, const void* data, size_t size) {
        void* p = nullptr;
        D3D12_RANGE read{0, 0}, written{0, size};
        check(r->Map(0, &read, &p), "map upload");
        std::memcpy(p, data, size);
        r->Unmap(0, &written);
    }
    static void download(Resource& r, void* data, size_t size) {
        void* p = nullptr;
        D3D12_RANGE read{0, size}, written{0, 0};
        check(r->Map(0, &read, &p), "map readback");
        std::memcpy(data, p, size);
        r->Unmap(0, &written);
    }
    ComPtr<ID3D12RootSignature> root(const D3D12_ROOT_PARAMETER* p, UINT n, UINT flags = 0,
                                     UINT samplerCount = 0,
                                     const D3D12_STATIC_SAMPLER_DESC* samplers = nullptr) {
        D3D12_ROOT_SIGNATURE_DESC d{};
        d.NumParameters = n;
        d.Flags = static_cast<D3D12_ROOT_SIGNATURE_FLAGS>(flags);
        d.NumStaticSamplers = samplerCount;
        d.pStaticSamplers = samplers;
        d.pParameters = p;
        ComPtr<ID3DBlob> blob, error;
        check(D3D12SerializeRootSignature(&d, D3D_ROOT_SIGNATURE_VERSION_1, &blob, &error),
              "root signature");
        ComPtr<ID3D12RootSignature> r;
        check(gpu->CreateRootSignature(0, blob->GetBufferPointer(), blob->GetBufferSize(),
                                       IID_PPV_ARGS(&r)),
              "root object");
        return r;
    }
    void barrier(const Resource& r, D3D12_RESOURCE_STATES before, D3D12_RESOURCE_STATES after) {
        D3D12_RESOURCE_BARRIER b{};
        b.Type = D3D12_RESOURCE_BARRIER_TYPE_TRANSITION;
        b.Transition = {r.Get(), D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES, before, after};
        list->ResourceBarrier(1, &b);
    }
    void begin(PSO& pso) {
        check(allocator->Reset(), "reset allocator");
        check(list->Reset(allocator.Get(), pso.Get()), "reset list");
        list->EndQuery(query.Get(), D3D12_QUERY_TYPE_TIMESTAMP, 0);
    }
    void commit() {
        list->EndQuery(query.Get(), D3D12_QUERY_TYPE_TIMESTAMP, 1);
        list->ResolveQueryData(query.Get(), D3D12_QUERY_TYPE_TIMESTAMP, 0, 2, timestamps.Get(), 0);
        check(list->Close(), "close");
        ID3D12CommandList* batch[] = {list.Get()};
        queue->ExecuteCommandLists(1, batch);
        check(queue->Signal(fence.Get(), ++serial), "queue signal");
        auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds(10);
        while (fence->GetCompletedValue() < serial) {
            if (std::chrono::steady_clock::now() > deadline)
                throw std::runtime_error("GPU timeout");
            std::this_thread::sleep_for(std::chrono::microseconds(100));
        }
        check(gpu->GetDeviceRemovedReason(), "device removed");
        uint64_t ticks[2]{};
        download(timestamps, ticks, sizeof ticks);
        if (ticks[0] > ticks[1])
            throw std::runtime_error("timestamp reversal");
        totalTicks += ticks[1] - ticks[0];
    }
};
} // namespace md
