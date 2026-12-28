// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#ifndef NOMINMAX
#define NOMINMAX
#endif
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <d3d12.h>
#include <dxgi1_6.h>
#include <wrl/client.h>
#include <array>
#include <cstdio>
#include <cstdint>
#include <cstring>
#include <stdexcept>
#include <string>
#include <vector>

namespace wsm {
using Microsoft::WRL::ComPtr;
constexpr unsigned width = 1280, height = 800, pitch = width * 4;
constexpr size_t frameSize = size_t(pitch) * height;
static_assert(pitch % D3D12_TEXTURE_DATA_PITCH_ALIGNMENT == 0);
using Pixels = std::vector<uint8_t>;

inline void check(HRESULT code, const char* op) {
    if (SUCCEEDED(code)) return;
    char detail[160]{};
    std::snprintf(detail,sizeof(detail),"%s failed (0x%08lx)",op,static_cast<unsigned long>(code));
    throw std::runtime_error(detail);
}
struct Handle {
    HANDLE h = nullptr;
    Handle()=default;
    Handle(const Handle&)=delete;
    Handle& operator=(const Handle&)=delete;
    ~Handle(){ if(h && h!=INVALID_HANDLE_VALUE) CloseHandle(h); }
};

class Presenter {
    static constexpr unsigned count=2;
    using Resource=ComPtr<ID3D12Resource>;
    ComPtr<IDXGIFactory4> factory;
    ComPtr<ID3D12Device> device;
    ComPtr<ID3D12CommandQueue> queue;
    ComPtr<IDXGISwapChain3> swap;
    ComPtr<ID3D12Fence> fence;
    Handle event,ready;
    std::array<Resource,count> images,uploads;
    std::array<ComPtr<ID3D12CommandAllocator>,count> allocators;
    ComPtr<ID3D12GraphicsCommandList> commands;
    Resource readback;
    uint64_t serial=0, retire[count]={};
    bool verify=false;
    bool offscreen=false;
    void wait(uint64_t mark) {
        if(!mark)return;
        auto value=fence->GetCompletedValue();
        if(value==UINT64_MAX)check(device->GetDeviceRemovedReason(),"device");
        if(value>=mark)return;
        check(fence->SetEventOnCompletion(mark,event.h),"fence event");
        if(WaitForSingleObject(event.h,5000)!=WAIT_OBJECT_0)
            throw std::runtime_error("GPU did not retire the window copy");
        check(device->GetDeviceRemovedReason(),"queue completion");
    }
    Resource buffer(D3D12_HEAP_TYPE type){
        D3D12_HEAP_PROPERTIES h{}; h.Type=type; h.CreationNodeMask=h.VisibleNodeMask=1;
        D3D12_RESOURCE_DESC d{};
        d.Dimension=D3D12_RESOURCE_DIMENSION_BUFFER;
        d.Width=frameSize;d.Height=d.DepthOrArraySize=d.MipLevels=d.SampleDesc.Count=1;
        d.Layout=D3D12_TEXTURE_LAYOUT_ROW_MAJOR;
        Resource b;
        check(device->CreateCommittedResource(&h,D3D12_HEAP_FLAG_NONE,&d,
           type==D3D12_HEAP_TYPE_UPLOAD?D3D12_RESOURCE_STATE_GENERIC_READ:D3D12_RESOURCE_STATE_COPY_DEST,
           nullptr,IID_PPV_ARGS(&b)),"staging buffer");
        return b;
    }
    D3D12_TEXTURE_COPY_LOCATION staging(ID3D12Resource* src) const {
        D3D12_TEXTURE_COPY_LOCATION copy{};
        copy.pResource=src;
        copy.Type=D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT;
        copy.PlacedFootprint.Footprint={DXGI_FORMAT_B8G8R8A8_UNORM,width,height,1,pitch};
        return copy;
    }
    void barrier(ID3D12Resource* image,D3D12_RESOURCE_STATES before,D3D12_RESOURCE_STATES after) {
        D3D12_RESOURCE_BARRIER b{};
        b.Type=D3D12_RESOURCE_BARRIER_TYPE_TRANSITION;
        b.Transition.pResource=image;
        b.Transition.Subresource=D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES;
        b.Transition.StateBefore=before; b.Transition.StateAfter=after;
        commands->ResourceBarrier(1,&b);
    }
public:
    std::wstring adapter;
    unsigned presentCount=0, readbacks=0, occluded=0;
    Presenter(HWND root,HWND child,bool verifyPixels,bool noWindow,bool requireAdreno):
            verify(verifyPixels),offscreen(noWindow) {
        check(CreateDXGIFactory2(0,IID_PPV_ARGS(&factory)),"DXGI factory");
        for(UINT i=0;;i++){
            ComPtr<IDXGIAdapter1> candidate;
            auto hr=factory->EnumAdapters1(i,&candidate);
            if(hr==DXGI_ERROR_NOT_FOUND)break;
            check(hr,"DXGI adapter");
            DXGI_ADAPTER_DESC1 desc{};check(candidate->GetDesc1(&desc),"device description");
            if(desc.Flags&DXGI_ADAPTER_FLAG_SOFTWARE)continue;
            if(requireAdreno && !std::wcsstr(desc.Description,L"Adreno"))continue;
            if(SUCCEEDED(D3D12CreateDevice(candidate.Get(),D3D_FEATURE_LEVEL_11_0,IID_PPV_ARGS(&device)))){
                adapter=desc.Description;break;
            }
        }
        if(!device)throw std::runtime_error("No matching D3D12 hardware adapter (no software fallback)");
        D3D12_COMMAND_QUEUE_DESC q{};q.Type=D3D12_COMMAND_LIST_TYPE_DIRECT;
        check(device->CreateCommandQueue(&q,IID_PPV_ARGS(&queue)),"native D3D12 queue");
        check(device->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&fence)),"native fence");
        event.h=CreateEventW(nullptr,FALSE,FALSE,nullptr);
        if(!event.h)throw std::runtime_error("cannot create fence event");
        if(!offscreen){
            DXGI_SWAP_CHAIN_DESC1 desc{};
            desc.Width=width;desc.Height=height;desc.Format=DXGI_FORMAT_B8G8R8A8_UNORM;
            desc.BufferUsage=DXGI_USAGE_RENDER_TARGET_OUTPUT;
            desc.SampleDesc.Count=1;desc.BufferCount=count;
            desc.Scaling=DXGI_SCALING_STRETCH;
            desc.SwapEffect=DXGI_SWAP_EFFECT_FLIP_DISCARD;
            desc.AlphaMode=DXGI_ALPHA_MODE_IGNORE;
            desc.Flags=DXGI_SWAP_CHAIN_FLAG_FRAME_LATENCY_WAITABLE_OBJECT;
            ComPtr<IDXGISwapChain1> initial;
            check(factory->CreateSwapChainForHwnd(queue.Get(),child,&desc,nullptr,nullptr,&initial),"flip swap chain");
            check(initial.As(&swap),"swap chain interface");
            check(factory->MakeWindowAssociation(root,DXGI_MWA_NO_ALT_ENTER|DXGI_MWA_NO_WINDOW_CHANGES),"borderless mode");
            check(swap->SetMaximumFrameLatency(1),"maximum frame latency");
            ready.h=swap->GetFrameLatencyWaitableObject();
            if(!ready.h)throw std::runtime_error("no frame-latency wait handle");
            DXGI_SWAP_CHAIN_DESC1 actual{};check(swap->GetDesc1(&actual),"swap chain description");
            BOOL exclusive=TRUE;check(swap->GetFullscreenState(&exclusive,nullptr),"windowed status");
            if(exclusive||actual.SwapEffect!=DXGI_SWAP_EFFECT_FLIP_DISCARD||actual.BufferCount!=count)
                throw std::runtime_error("unexpected swap chain settings");
        }
        for(unsigned i=0;i<count;i++){
            if(swap)check(swap->GetBuffer(i,IID_PPV_ARGS(&images[i])),"backbuffer");
            else {
                D3D12_HEAP_PROPERTIES h{};h.Type=D3D12_HEAP_TYPE_DEFAULT;h.CreationNodeMask=h.VisibleNodeMask=1;
                D3D12_RESOURCE_DESC d{};d.Dimension=D3D12_RESOURCE_DIMENSION_TEXTURE2D;
                d.Format=DXGI_FORMAT_B8G8R8A8_UNORM;d.Width=width;d.Height=height;d.DepthOrArraySize=d.MipLevels=d.SampleDesc.Count=1;
                check(device->CreateCommittedResource(&h,D3D12_HEAP_FLAG_NONE,&d,D3D12_RESOURCE_STATE_COMMON,nullptr,IID_PPV_ARGS(&images[i])),"offscreen image");
            }
            uploads[i]=buffer(D3D12_HEAP_TYPE_UPLOAD);
            check(device->CreateCommandAllocator(D3D12_COMMAND_LIST_TYPE_DIRECT,IID_PPV_ARGS(&allocators[i])),"command allocator");
        }
        if(verify)readback=buffer(D3D12_HEAP_TYPE_READBACK);
        check(device->CreateCommandList(0,D3D12_COMMAND_LIST_TYPE_DIRECT,allocators[0].Get(),nullptr,IID_PPV_ARGS(&commands)),"command list");
        check(commands->Close(),"initial close");
    }
    ~Presenter(){try{wait(serial);}catch(...){}}
    HRESULT stats(DXGI_FRAME_STATISTICS &v){return swap->GetFrameStatistics(&v);}
    UINT presentId(){UINT id=0;check(swap->GetLastPresentCount(&id),"present counter");return id;}
    bool onOutput(HMONITOR which){
        ComPtr<IDXGIOutput> out;
        if(FAILED(swap->GetContainingOutput(&out)))return false;
        DXGI_OUTPUT_DESC d{};return SUCCEEDED(out->GetDesc(&d))&&d.Monitor==which&&d.AttachedToDesktop;
    }
    void put(const Pixels& pixels) {
        if(pixels.size()!=frameSize)throw std::runtime_error("unexpected source geometry");
        if(ready.h && !verify){
            const DWORD w=WaitForSingleObject(ready.h,250);
            if(w==WAIT_FAILED)throw std::runtime_error("wait for presentation failed");
        }
        const unsigned i=swap?swap->GetCurrentBackBufferIndex():unsigned(serial%count);
        if(i>=count)throw std::runtime_error("invalid DXGI index");
        wait(retire[i]);
        void* dst=nullptr;D3D12_RANGE none{};
        check(uploads[i]->Map(0,&none,&dst),"map upload");
        std::memcpy(dst,pixels.data(),frameSize);
        uploads[i]->Unmap(0,nullptr);
        check(allocators[i]->Reset(),"allocator reset");
        check(commands->Reset(allocators[i].Get(),nullptr),"command reset");
        auto* image=images[i].Get();
        auto in=staging(uploads[i].Get());
        D3D12_TEXTURE_COPY_LOCATION texture{};
        texture.pResource=image; texture.Type=D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX;
        barrier(image,D3D12_RESOURCE_STATE_PRESENT,D3D12_RESOURCE_STATE_COPY_DEST);
        commands->CopyTextureRegion(&texture,0,0,0,&in,nullptr);
        if(verify) {
            auto out=staging(readback.Get());
            barrier(image,D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_COPY_SOURCE);
            commands->CopyTextureRegion(&out,0,0,0,&texture,nullptr);
            barrier(image,D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_PRESENT);
        } else barrier(image,D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_PRESENT);
        check(commands->Close(),"close copy");
        ID3D12CommandList* lists[]={commands.Get()};
        queue->ExecuteCommandLists(1,lists);
        const uint64_t next=serial+1;
        check(queue->Signal(fence.Get(),next),"signal copy");
        retire[i]=serial=next;
        if(swap){
            const HRESULT hr=swap->Present(1,0);
            check(hr,"Present");
            if(hr==DXGI_STATUS_OCCLUDED)++occluded;
            ++presentCount;
        }
        if(verify){
            wait(serial);
            D3D12_RANGE writes{0,frameSize};void* p=nullptr;
            check(readback->Map(0,&writes,&p),"map readback");
            const bool identical=std::memcmp(p,pixels.data(),frameSize)==0;
            readback->Unmap(0,&none);
            if(!identical)throw std::runtime_error("D3D12 image readback differs from source");
            ++readbacks;
        }
    }
};
}
