// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "presenter.hpp"
#include <winhttp.h>
#include <wincodec.h>
#include <algorithm>
#include <atomic>
#include <charconv>
#include <condition_variable>
#include <cwchar>
#include <deque>
#include <mutex>
#include <thread>
#include <memory>

namespace wsm {
struct Internet {
    HINTERNET h=nullptr;
    Internet()=default;
    Internet(const Internet&)=delete;
    Internet& operator=(const Internet&)=delete;
    ~Internet(){if(h)WinHttpCloseHandle(h);}
};
inline void ok(BOOL passed,const char* text){
    if(!passed)throw std::runtime_error(std::string(text)+" Win32 "+std::to_string(GetLastError()));
}
struct Reply {
    DWORD code=0; std::wstring seq,rect,format; Pixels data;
};
class Local {
    Internet session,server;
    std::wstring headers;
    static std::wstring field(HINTERNET q,const wchar_t* name){
        wchar_t s[128]={};DWORD n=sizeof s;
        if(!WinHttpQueryHeaders(q,WINHTTP_QUERY_CUSTOM,name,s,&n,WINHTTP_NO_HEADER_INDEX)){
            if(GetLastError()==ERROR_WINHTTP_HEADER_NOT_FOUND)return {};
            throw std::runtime_error("invalid HTTP field");
        }
        return std::wstring(s,n/sizeof(wchar_t));
    }
public:
    explicit Local(unsigned port){
        if(port!=8081&&port!=18081)throw std::runtime_error("loopback panel port must be 8081 or 18081");
        session.h=WinHttpOpen(L"WSM-Window/1",WINHTTP_ACCESS_TYPE_NO_PROXY,WINHTTP_NO_PROXY_NAME,WINHTTP_NO_PROXY_BYPASS,0);
        ok(session.h!=nullptr,"HTTP session");
        ok(WinHttpSetTimeouts(session.h,1200,1500,2000,3500),"HTTP timeout");
        server.h=WinHttpConnect(session.h,L"127.0.0.1",INTERNET_PORT(port),0);
        ok(server.h!=nullptr,"loopback only");
        headers=L"Origin: http://127.0.0.1:"+std::to_wstring(port)+L"\r\nContent-Type: application/json\r\nCache-Control: no-store\r\n";
    }
    Reply call(const wchar_t* url,const std::wstring& extra={},const std::string& msg={}){
        Internet q;
        q.h=WinHttpOpenRequest(server.h,msg.empty()?L"GET":L"POST",url,nullptr,WINHTTP_NO_REFERER,
            WINHTTP_DEFAULT_ACCEPT_TYPES,WINHTTP_FLAG_REFRESH);
        ok(q.h!=nullptr,"HTTP request");
        DWORD disable=WINHTTP_DISABLE_COOKIES|WINHTTP_DISABLE_REDIRECTS|WINHTTP_DISABLE_AUTHENTICATION;
        ok(WinHttpSetOption(q.h,WINHTTP_OPTION_DISABLE_FEATURE,&disable,sizeof disable),"HTTP isolation");
        auto h=headers+extra;
        ok(WinHttpSendRequest(q.h,h.c_str(),DWORD(h.size()),msg.empty()?nullptr:const_cast<char*>(msg.data()),DWORD(msg.size()),DWORD(msg.size()),0),"HTTP send");
        ok(WinHttpReceiveResponse(q.h,nullptr),"HTTP receive");
        Reply r;
        DWORD n=sizeof r.code;
        ok(WinHttpQueryHeaders(q.h,WINHTTP_QUERY_STATUS_CODE|WINHTTP_QUERY_FLAG_NUMBER,
            WINHTTP_HEADER_NAME_BY_INDEX,&r.code,&n,WINHTTP_NO_HEADER_INDEX),"status");
        if(r.code!=200)return r;
        r.seq=field(q.h,L"X-WSM-Frame");r.rect=field(q.h,L"X-WSM-Rect");r.format=field(q.h,L"X-WSM-Format");
        DWORD size=0;n=sizeof size;
        ok(WinHttpQueryHeaders(q.h,WINHTTP_QUERY_CONTENT_LENGTH|WINHTTP_QUERY_FLAG_NUMBER,WINHTTP_HEADER_NAME_BY_INDEX,&size,&n,WINHTTP_NO_HEADER_INDEX),"length");
        if(!size||size>frameSize+65536)throw std::runtime_error("bad frame length");
        r.data.resize(size);
        DWORD at=0;
        while(at<size){
            DWORD got=0;
            ok(WinHttpReadData(q.h,r.data.data()+at,size-at,&got),"HTTP body");
            if(!got)throw std::runtime_error("incomplete frame");
            at+=got;
        }
        return r;
    }
    bool desktop(){
        const auto r=call(L"/api/status");
        if(r.code!=200||r.data.size()>16384)return false;
        std::string q;
        for(uint8_t ch:r.data)if(ch>32)q.push_back(char(ch));
        return q.find(R"("aqua":"desktop")")!=q.npos &&
               q.find(R"("connected":true)")!=q.npos && q.find(R"("power":true)")!=q.npos;
    }
};
inline uint64_t counter(const std::wstring& x){
    if(x.empty()||x.size()>18||x.find_first_not_of(L"0123456789")!=x.npos)
        throw std::runtime_error("invalid unsigned counter");
    uint64_t n=0;
    for(wchar_t c:x)n=n*10+unsigned(c-'0');
    return n;
}
inline std::array<unsigned,4> bounds(const std::wstring& s){
    std::array<unsigned,4> a={0,0,width,height};
    if(s.empty())return a;
    size_t from=0;
    for(unsigned i=0;i<4;i++){
        size_t end=s.find(',',from);
        if((end==s.npos)!=(i==3))throw std::runtime_error("invalid region format");
        uint64_t n=counter(s.substr(from,end-from));
        if(n>width)throw std::runtime_error("oversized region");
        a[i]=unsigned(n);from=end+1;
    }
    if(a[0]+a[2]>width||a[1]+a[3]>height||a[2]<16||a[3]<16)throw std::runtime_error("outside panel");
    return a;
}
class Decoder {
    ComPtr<IWICImagingFactory> wic;
    Pixels base;
public:
    Decoder(){
        check(CoCreateInstance(CLSID_WICImagingFactory,nullptr,CLSCTX_INPROC_SERVER,IID_PPV_ARGS(&wic)),"WIC");
    }
    Pixels image(const Reply& r){
        auto rect=bounds(r.rect);
        auto x=rect[0],y=rect[1],w=rect[2],h=rect[3];
        const unsigned l=x?8:0,t=y?8:0,rr=x+w<width?8:0,bb=y+h<height?8:0;
        if(l+rr>=w||t+bb>=h)throw std::runtime_error("invalid MCU overlap");
        ComPtr<IWICStream> stream;
        check(wic->CreateStream(&stream),"image stream");
        check(stream->InitializeFromMemory(const_cast<BYTE*>(r.data.data()),DWORD(r.data.size())),"image data");
        ComPtr<IWICBitmapDecoder> decoder;
        check(wic->CreateDecoderFromStream(stream.Get(),nullptr,WICDecodeMetadataCacheOnDemand,&decoder),"JPEG");
        GUID kind{};check(decoder->GetContainerFormat(&kind),"file type");
        if(kind!=GUID_ContainerFormatJpeg)throw std::runtime_error("unexpected codec");
        ComPtr<IWICBitmapFrameDecode> frame;check(decoder->GetFrame(0,&frame),"JPEG frame");
        UINT rw=0,rh=0;check(frame->GetSize(&rw,&rh),"image size");
        if(w!=rw||h!=rh)throw std::runtime_error("JPEG geometry mismatch");
        ComPtr<IWICFormatConverter> cv;check(wic->CreateFormatConverter(&cv),"format converter");
        check(cv->Initialize(frame.Get(),GUID_WICPixelFormat32bppBGRA,WICBitmapDitherTypeNone,nullptr,0,
                              WICBitmapPaletteTypeCustom),"BGRA conversion");
        if(r.rect.empty())base.resize(frameSize);
        if(base.size()!=frameSize)throw std::runtime_error("missing base image");
        WICRect slice={int(l),int(t),int(w-l-rr),int(h-t-bb)};
        const size_t offset=size_t(y+t)*pitch+(x+l)*4;
        check(cv->CopyPixels(&slice,pitch,UINT(base.size()-offset),base.data()+offset),"copy JPEG");
        return base;
    }
};
struct Options {
    unsigned port=18081,limit=0,seconds=35;
    bool raw=false,checkPixels=false,pattern=false,offscreen=false,adreno=false,full=false;
};
struct Receiver {
    std::mutex lock;
    std::shared_ptr<Pixels> latest;
    std::string error;
    uint64_t sequence=0,bytes=0;
    unsigned received=0,dropped=0,patches=0;
    std::atomic<bool> stop{false},connected{false};
    Handle available;
    Receiver(){available.h=CreateEventW(nullptr,FALSE,FALSE,nullptr);ok(available.h!=nullptr,"frame signal");}
    void run(Options args){
        const auto init=CoInitializeEx(nullptr,COINIT_MULTITHREADED);
        try{
            check(init,"COM decoder");
            Local client(args.port);
            std::unique_ptr<Decoder> decoder;
            if(!args.raw)decoder=std::make_unique<Decoder>();
            uint64_t after=0,nextStatus=0;
            while(!stop){
                try{
                    if(GetTickCount64()>=nextStatus){
                        const bool state=client.desktop();
                        nextStatus=GetTickCount64()+(state?1200:350);
                        connected=state;
                        if(!state){after=0;Sleep(330);continue;}
                    }
                    if(!connected){Sleep(70);continue;}
                    auto h=L"X-WSM-After: "+std::to_wstring(after)+L"\r\n"+
                       (args.raw?L"X-WSM-Native: 1\r\n":L"X-WSM-Patch: 1\r\n");
                    Reply r=client.call(args.raw?L"/desktop.bgra":L"/frame.jpg",h);
                    if(r.code==204){Sleep(3);continue;}
                    if(r.code!=200)throw std::runtime_error("panel HTTP "+std::to_string(r.code));
                    const auto seq=counter(r.seq);
                    if(!seq||(!r.rect.empty()&&(!after||seq!=after+1)))throw std::runtime_error("patch without prior frame");
                    if(args.raw&&(r.data.size()!=frameSize||r.format!=L"BGRA8 1280 800 5120"||!r.rect.empty()))
                        throw std::runtime_error("unsupported raw frame");
                    const size_t transfer=r.data.size();
                    auto v=std::make_shared<Pixels>(args.raw?std::move(r.data):decoder->image(r));
                    {
                        std::lock_guard<std::mutex> l(lock);
                        if(latest)++dropped;
                        latest=std::move(v);
                        sequence=after=seq;bytes+=transfer;++received;
                        if(!r.rect.empty())++patches;
                        error.clear();
                    }
                    SetEvent(available.h);
                } catch(const std::exception& e) {
                    after=0;nextStatus=0;connected=false;
                    {std::lock_guard<std::mutex> l(lock);error=e.what();}
                    Sleep(350);
                }
            }
        }catch(const std::exception& e){
            {std::lock_guard<std::mutex> l(lock);error=e.what();}
            stop=true;SetEvent(available.h);
        }
        if(SUCCEEDED(init))CoUninitialize();
    }
};
}
