// SPDX-License-Identifier: GPL-3.0-or-later
#include <wsl/winadapter.h>
#include <directx/d3d12.h>
#include <directx/dxcore.h>
#include <dxguids/dxguids.h>
#include <cstdio>
#include <cstring>
#include <vector>
int main(){
 setbuf(stdout,nullptr);
 IDXCoreAdapterFactory* f=nullptr;
 HRESULT hr=DXCoreCreateAdapterFactory(IID_PPV_ARGS(&f)); printf("DXCore=%08x\n",unsigned(hr));
 if(FAILED(hr))return 1;
 IDXCoreAdapterList* list=nullptr;
 if(FAILED(f->CreateAdapterList(1,&DXCORE_ADAPTER_ATTRIBUTE_D3D12_GRAPHICS,IID_PPV_ARGS(&list))))return 2;
 int rc=3;
 for(unsigned i=0;i<list->GetAdapterCount();i++){
  IDXCoreAdapter* a=nullptr; if(FAILED(list->GetAdapter(i,IID_PPV_ARGS(&a))))continue;
  DXCoreHardwareID hw{};bool hardware=false; char name[500]={};LUID luid{};uint64_t driver=0;
  a->GetProperty(DXCoreAdapterProperty::DriverDescription,sizeof(name),name);
  a->GetProperty(DXCoreAdapterProperty::IsHardware,&hardware);
  a->GetProperty(DXCoreAdapterProperty::HardwareID,&hw);
  a->GetProperty(DXCoreAdapterProperty::InstanceLuid,&luid);
  a->GetProperty(DXCoreAdapterProperty::DriverVersion,&driver);
  printf("adapter[%u] name=%s hardware=%d vendor=%04x device=%04x luid=%08x:%08x driver=%llx\n",i,name,hardware,hw.vendorID,hw.deviceID,unsigned(luid.HighPart),luid.LowPart,(unsigned long long)driver);
  if(!hardware){a->Release();continue;}
  ID3D12Device* dev=nullptr;
  hr=D3D12CreateDevice(a,D3D_FEATURE_LEVEL_11_0,IID_PPV_ARGS(&dev));
  printf("D3D12CreateDevice=%08x\n",unsigned(hr));
  if(SUCCEEDED(hr)){
   D3D12_FEATURE_DATA_D3D12_OPTIONS opt{}; D3D12_FEATURE_DATA_D3D12_OPTIONS1 opt1{};
   D3D12_FEATURE_DATA_D3D12_OPTIONS3 opt3{}; D3D12_FEATURE_DATA_D3D12_OPTIONS4 opt4{};
   D3D12_FEATURE_DATA_D3D12_OPTIONS12 opt12{};
   dev->CheckFeatureSupport(D3D12_FEATURE_D3D12_OPTIONS,&opt,sizeof opt);
   dev->CheckFeatureSupport(D3D12_FEATURE_D3D12_OPTIONS1,&opt1,sizeof opt1);
   dev->CheckFeatureSupport(D3D12_FEATURE_D3D12_OPTIONS3,&opt3,sizeof opt3);
   dev->CheckFeatureSupport(D3D12_FEATURE_D3D12_OPTIONS4,&opt4,sizeof opt4);
   dev->CheckFeatureSupport(D3D12_FEATURE_D3D12_OPTIONS12,&opt12,sizeof opt12);
   printf("bindingTier=%u heaps=%u typedUAVmore=%u wave=%u int64=%u doubles=%u fp16=%u enhancedBarriers=%u\n",opt.ResourceBindingTier,opt.ResourceHeapTier,opt.TypedUAVLoadAdditionalFormats,opt1.WaveOps,opt1.Int64ShaderOps,opt.DoublePrecisionFloatShaderOps,opt4.Native16BitShaderOpsSupported,opt12.EnhancedBarriersSupported);
   for(int j=0x68;j>=0x60;--j){D3D12_FEATURE_DATA_SHADER_MODEL sm{(D3D_SHADER_MODEL)j};if(SUCCEEDED(dev->CheckFeatureSupport(D3D12_FEATURE_SHADER_MODEL,&sm,sizeof sm))){printf("shaderModel=%x\n",sm.HighestShaderModel);break;}}
   D3D_FEATURE_LEVEL levels[]={D3D_FEATURE_LEVEL_11_0,D3D_FEATURE_LEVEL_11_1,D3D_FEATURE_LEVEL_12_0,D3D_FEATURE_LEVEL_12_1,D3D_FEATURE_LEVEL_12_2};
   D3D12_FEATURE_DATA_FEATURE_LEVELS fl{5,levels};
   dev->CheckFeatureSupport(D3D12_FEATURE_FEATURE_LEVELS,&fl,sizeof fl);printf("featureLevel=%04x\n",fl.MaxSupportedFeatureLevel);
   dev->Release();rc=0;
  }a->Release();
 }
 list->Release();f->Release();return rc;
}
