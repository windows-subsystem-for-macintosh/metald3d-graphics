// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <wsl/winadapter.h>
#include <wsl/wrladapter.h>
#include <directx/d3d12.h>
#include <directx/dxcore.h>
#include <dxguids/dxguids.h>
#include <cstdio>
#include <cstdint>
#include <cstring>
#include <string>
#include <stdexcept>
#include <vector>
#include <fstream>
#include <chrono>
#include <thread>
#include <algorithm>
using Microsoft::WRL::ComPtr;
static inline void chk(HRESULT hr,const char* op) {
    if (FAILED(hr)) {
        char msg[128]; snprintf(msg,sizeof msg,"%s hr=%08x",op,(unsigned)hr);
        throw std::runtime_error(msg);
    }
}
static inline double ms_now(){
    return std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now().time_since_epoch()).count();
}
struct Pipe {
    ComPtr<ID3D12Device> dev;
    ComPtr<ID3D12CommandQueue> queue;
    ComPtr<ID3D12CommandAllocator> alloc;
    ComPtr<ID3D12GraphicsCommandList> cmd;
    ComPtr<ID3D12RootSignature> sig;
    ComPtr<ID3D12PipelineState> pso;
    ComPtr<ID3D12Resource> src,output,readback;
    ComPtr<ID3D12Fence> fence;
    ComPtr<ID3D12QueryHeap> queries;
    ComPtr<ID3D12Resource> timestamp;
    uint64_t freq=0, *ticks=nullptr;
    double gpu_ms=0;
    uint64_t at=0, size_in=0, size_out=0;
    uint8_t* upload=nullptr;
    uint8_t* result=nullptr;
    bool direct=false;
    std::string name;
    LUID luid{};
    Pipe(const char* path,size_t inlen,size_t outlen,bool wantdirect=false):size_in(inlen),size_out(outlen){
        ComPtr<IDXCoreAdapterFactory> factory;
        chk(DXCoreCreateAdapterFactory(IID_PPV_ARGS(&factory)),"factory");
        ComPtr<IDXCoreAdapterList> list;
        chk(factory->CreateAdapterList(1,&DXCORE_ADAPTER_ATTRIBUTE_D3D12_GRAPHICS,IID_PPV_ARGS(&list)),"list");
        for(unsigned i=0;i<list->GetAdapterCount();++i){
            ComPtr<IDXCoreAdapter> ad;
            chk(list->GetAdapter(i,IID_PPV_ARGS(&ad)),"adapter");
            char buf[512]={};bool hardware=false;
            chk(ad->GetProperty(DXCoreAdapterProperty::IsHardware,&hardware),"IsHardware");
            chk(ad->GetProperty(DXCoreAdapterProperty::DriverDescription,sizeof buf,buf),"DriverDescription");
            if(!hardware||!strstr(buf,"Adreno")||!strstr(buf,"8cx Gen 3"))continue;
            name=buf;
            chk(ad->GetProperty(DXCoreAdapterProperty::InstanceLuid,&luid),"luid");
            chk(D3D12CreateDevice(ad.Get(),D3D_FEATURE_LEVEL_11_0,IID_PPV_ARGS(&dev)),"device");
            break;
        }
        if(!dev)throw std::runtime_error("no matching hardware Adreno");
        D3D12_FEATURE_DATA_ARCHITECTURE1 a{};
        chk(dev->CheckFeatureSupport(D3D12_FEATURE_ARCHITECTURE1,&a,sizeof a),"UMA");
        fprintf(stderr,"GPU=%s luid=%08x:%08x hw=1 UMA=%d coherent=%d tile=%d\n",name.c_str(),(unsigned)luid.HighPart,luid.LowPart,a.UMA,a.CacheCoherentUMA,a.TileBasedRenderer);
        D3D12_COMMAND_QUEUE_DESC q{};q.Type=D3D12_COMMAND_LIST_TYPE_DIRECT;
        chk(dev->CreateCommandQueue(&q,IID_PPV_ARGS(&queue)),"queue");
        chk(dev->CreateCommandAllocator(q.Type,IID_PPV_ARGS(&alloc)),"allocator");
        chk(dev->CreateCommandList(0,q.Type,alloc.Get(),nullptr,IID_PPV_ARGS(&cmd)),"command list");
        chk(cmd->Close(),"init close");
        chk(dev->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&fence)),"fence");
        D3D12_ROOT_PARAMETER params[3]{};
        params[0].ParameterType=D3D12_ROOT_PARAMETER_TYPE_SRV;
        params[1].ParameterType=D3D12_ROOT_PARAMETER_TYPE_UAV;
        params[2].ParameterType=D3D12_ROOT_PARAMETER_TYPE_32BIT_CONSTANTS;
        params[2].Constants.Num32BitValues=4;
        D3D12_ROOT_SIGNATURE_DESC r{};
        r.NumParameters=3;r.pParameters=params;
        ComPtr<ID3DBlob> blob,errors;
        HRESULT hr=D3D12SerializeRootSignature(&r,D3D_ROOT_SIGNATURE_VERSION_1,&blob,&errors);
        if(FAILED(hr)&&errors)fprintf(stderr,"root %s\n",(char*)errors->GetBufferPointer());
        chk(hr,"serialize");
        chk(dev->CreateRootSignature(0,blob->GetBufferPointer(),blob->GetBufferSize(),IID_PPV_ARGS(&sig)),"signature");
        std::ifstream file(path,std::ios::binary);
        std::vector<char> data((std::istreambuf_iterator<char>(file)),{});
        if(data.empty())throw std::runtime_error("shader not found");
        D3D12_COMPUTE_PIPELINE_STATE_DESC desc{};
        desc.pRootSignature=sig.Get();
        desc.CS={data.data(),data.size()};
        hr=dev->CreateComputePipelineState(&desc,IID_PPV_ARGS(&pso));
        if(FAILED(hr))fprintf(stderr,"DeviceRemoved=%08x\n",(unsigned)dev->GetDeviceRemovedReason());
        chk(hr,"create pipeline");
        auto make=[&](size_t len,D3D12_HEAP_TYPE heap,D3D12_RESOURCE_STATES state, bool uav,ID3D12Resource** obj){
            D3D12_HEAP_PROPERTIES props{};props.Type=heap;
            props.CreationNodeMask=props.VisibleNodeMask=1;
            if(heap==D3D12_HEAP_TYPE_CUSTOM){props.CPUPageProperty=D3D12_CPU_PAGE_PROPERTY_WRITE_BACK;props.MemoryPoolPreference=D3D12_MEMORY_POOL_L0;}
            D3D12_RESOURCE_DESC d{};
            d.Dimension=D3D12_RESOURCE_DIMENSION_BUFFER;d.Width=len;d.Height=d.DepthOrArraySize=d.MipLevels=d.SampleDesc.Count=1;
            d.Layout=D3D12_TEXTURE_LAYOUT_ROW_MAJOR;
            if(uav)d.Flags=D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS;
            chk(dev->CreateCommittedResource(&props,D3D12_HEAP_FLAG_NONE,&d,state,nullptr,IID_PPV_ARGS(obj)),"buffer");
        };
        D3D12_QUERY_HEAP_DESC hd{D3D12_QUERY_HEAP_TYPE_TIMESTAMP,2,0};
        if(SUCCEEDED(queue->GetTimestampFrequency(&freq))&&freq>0&&SUCCEEDED(dev->CreateQueryHeap(&hd,IID_PPV_ARGS(&queries)))){
            make(16,D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST,false,timestamp.GetAddressOf());
            chk(timestamp->Map(0,nullptr,(void**)&ticks),"map timestamps");
        }
        make(inlen,D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ,false,src.GetAddressOf());
        direct=wantdirect&&a.UMA;
        make(outlen,direct?D3D12_HEAP_TYPE_CUSTOM:D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,true,output.GetAddressOf());
        if(!direct)make(outlen,D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST,false,readback.GetAddressOf());
        D3D12_RANGE noRead{0,0};
        chk(src->Map(0,&noRead,(void**)&upload),"map input");
        chk((direct?output:readback)->Map(0,nullptr,(void**)&result),"map output");
    }
    void run(unsigned w,unsigned h,unsigned stride,unsigned format,unsigned gx=16,unsigned gy=16){
        chk(alloc->Reset(),"alloc reset");chk(cmd->Reset(alloc.Get(),pso.Get()),"reset");
        cmd->SetComputeRootSignature(sig.Get());
        cmd->SetComputeRootShaderResourceView(0,src->GetGPUVirtualAddress());
        cmd->SetComputeRootUnorderedAccessView(1,output->GetGPUVirtualAddress());
        const uint32_t params[]={w,h,stride,format};
        cmd->SetComputeRoot32BitConstants(2,4,params,0);
        if(queries)cmd->EndQuery(queries.Get(),D3D12_QUERY_TYPE_TIMESTAMP,0);
        cmd->Dispatch((w+gx-1)/gx,(h+gy-1)/gy,1);
        D3D12_RESOURCE_BARRIER b{};
        if(!direct){
            b.Type=D3D12_RESOURCE_BARRIER_TYPE_TRANSITION;
            b.Transition={output.Get(),D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_SOURCE};
            cmd->ResourceBarrier(1,&b);
            cmd->CopyResource(readback.Get(),output.Get());
            std::swap(b.Transition.StateBefore,b.Transition.StateAfter);
            cmd->ResourceBarrier(1,&b);
        }else{
            b.Type=D3D12_RESOURCE_BARRIER_TYPE_UAV;b.UAV.pResource=output.Get();
            cmd->ResourceBarrier(1,&b);
        }
        if(queries){
            cmd->EndQuery(queries.Get(),D3D12_QUERY_TYPE_TIMESTAMP,1);
            cmd->ResolveQueryData(queries.Get(),D3D12_QUERY_TYPE_TIMESTAMP,0,2,timestamp.Get(),0);
        }
        chk(cmd->Close(),"close");
        ID3D12CommandList* lists[]={cmd.Get()};queue->ExecuteCommandLists(1,lists);
        chk(queue->Signal(fence.Get(),++at),"signal");
        const double start=ms_now();
        while(fence->GetCompletedValue()<at){
            if(ms_now()-start>5000)throw std::runtime_error("GPU timeout");
            std::this_thread::sleep_for(std::chrono::microseconds(80));
        }
        if(ticks&&ticks[1]>=ticks[0])gpu_ms=(ticks[1]-ticks[0])*1e3/freq;
        if(fence->GetCompletedValue()==UINT64_MAX)chk(dev->GetDeviceRemovedReason(),"removed");
    }
};
