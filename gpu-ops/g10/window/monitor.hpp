// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "presenter.hpp"
#include <fstream>
#include <iomanip>
#include <cwchar>
#include <chrono>

struct Monitor {
    HMONITOR screen=nullptr;
    RECT rect{};
    std::wstring device;
    unsigned num=0,den=1,maxHz=0;
};
inline Monitor internalPanel(std::ostream& out) {
    UINT32 n=0,m=0;
    if(GetDisplayConfigBufferSizes(QDC_ONLY_ACTIVE_PATHS,&n,&m)!=ERROR_SUCCESS)throw std::runtime_error("display inventory");
    std::vector<DISPLAYCONFIG_PATH_INFO> paths(n);
    std::vector<DISPLAYCONFIG_MODE_INFO> modes(m);
    if(QueryDisplayConfig(QDC_ONLY_ACTIVE_PATHS,&n,paths.data(),&m,modes.data(),nullptr)!=ERROR_SUCCESS)
        throw std::runtime_error("active display path");
    Monitor active{};
    for(unsigned i=0;i<n;++i){
        const auto& p=paths[i];
        DISPLAYCONFIG_SOURCE_DEVICE_NAME src{};
        src.header={DISPLAYCONFIG_DEVICE_INFO_GET_SOURCE_NAME,sizeof src,p.sourceInfo.adapterId,p.sourceInfo.id};
        if(DisplayConfigGetDeviceInfo(&src.header)!=ERROR_SUCCESS)continue;
        const auto tech=p.targetInfo.outputTechnology;
        const auto hz=p.targetInfo.refreshRate;
        const bool physical=tech==DISPLAYCONFIG_OUTPUT_TECHNOLOGY_INTERNAL||tech==DISPLAYCONFIG_OUTPUT_TECHNOLOGY_DISPLAYPORT_EMBEDDED||
            tech==DISPLAYCONFIG_OUTPUT_TECHNOLOGY_LVDS;
        DEVMODEW dm{};dm.dmSize=sizeof dm;
        if(!EnumDisplaySettingsW(src.viewGdiDeviceName,ENUM_CURRENT_SETTINGS,&dm))continue;
        out<<"path="<<i<<" internal="<<physical<<" tech="<<unsigned(tech)<<" size="<<dm.dmPelsWidth<<'x'<<dm.dmPelsHeight
        <<" refresh="<<hz.Numerator<<'/'<<hz.Denominator<<" hz="<<dm.dmDisplayFrequency<<" x="<<dm.dmPosition.x<<" y="<<dm.dmPosition.y<<std::endl;
        if(!physical)continue;
        RECT r{dm.dmPosition.x,dm.dmPosition.y,dm.dmPosition.x+LONG(dm.dmPelsWidth),dm.dmPosition.y+LONG(dm.dmPelsHeight)};
        auto h=MonitorFromRect(&r,MONITOR_DEFAULTTONULL);
        MONITORINFOEXW info{};info.cbSize=sizeof info;
        if(!h||!GetMonitorInfoW(h,&info)||std::wcscmp(info.szDevice,src.viewGdiDeviceName))continue;
        active={h,info.rcMonitor,src.viewGdiDeviceName,hz.Denominator?hz.Numerator:dm.dmDisplayFrequency,hz.Denominator?hz.Denominator:1,0};
        for(unsigned j=0;EnumDisplaySettingsW(info.szDevice,j,&dm);j++)
            if(dm.dmPelsWidth==DWORD(r.right-r.left)&&dm.dmPelsHeight==DWORD(r.bottom-r.top))
                active.maxHz=std::max(active.maxHz,unsigned(dm.dmDisplayFrequency));
        out<<"internal_mode_max_hz="<<active.maxHz<<std::endl;
    }
    if(!active.screen)throw std::runtime_error("no internal screen; refusing virtual-only validation");
    return active;
}
