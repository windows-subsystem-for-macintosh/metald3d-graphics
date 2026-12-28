// SPDX-License-Identifier: GPL-3.0-or-later
#include "channel.hpp"
#include <windowsx.h>
#include <cstdlib>

namespace wsm {
int keyCode(unsigned k){
    if(k>='A'&&k<='Z')return int(4+k-'A');
    if(k>='1'&&k<='9')return int(30+k-'1');
    switch(k){
    case '0':return 39;case VK_RETURN:return 40;case VK_ESCAPE:return 41;
    case VK_BACK:return 42;case VK_TAB:return 43;case VK_SPACE:return 44;
    case VK_OEM_MINUS:return 45;case VK_OEM_PLUS:return 46;case VK_OEM_4:return 47;
    case VK_OEM_6:return 48;case VK_OEM_5:return 49;case VK_OEM_1:return 51;
    case VK_OEM_7:return 52;case VK_OEM_3:return 53;case VK_OEM_COMMA:return 54;
    case VK_OEM_PERIOD:return 55;case VK_OEM_2:return 56;
    case VK_HOME:return 74;case VK_PRIOR:return 75;case VK_DELETE:return 76;
    case VK_END:return 77;case VK_NEXT:return 78;case VK_RIGHT:return 79;
    case VK_LEFT:return 80;case VK_DOWN:return 81;case VK_UP:return 82;
    default:return 0;
    }
}
struct Input {
    struct Item { std::string json; bool move; int vx=0,vy=0; };
    std::deque<Item> pending;
    std::mutex mutex;
    std::condition_variable ready;
    std::atomic<unsigned> ack{0},lost{0};
    bool done=false;
    void send(std::string s,bool motion=false,bool release=false){
        std::lock_guard<std::mutex> guard(mutex);
        if(done)return;
        if(motion&&!pending.empty()&&pending.back().move)pending.pop_back();
        if(pending.size()>=64){
            if(!release){++lost;return;}
            pending.clear();
        }
        pending.push_back({std::move(s),motion});ready.notify_one();
    }
    std::atomic<unsigned> merged{0}, wheelEvents{0};
    std::atomic<long long> wheelIn{0},wheelSent{0};
    void wheel(int x,int y){
        std::lock_guard<std::mutex> guard(mutex);
        if(done || (!x && !y))return;
        ++wheelEvents;
        wheelIn+=y;
        // Merge adjacent not-yet-dispatched deltas, never across a key, a
        // button or a direction reversal. The panel accepts up to 8 units.
        if(!pending.empty()){
            auto& tail=pending.back();
            if(((x && !y && !tail.vy && tail.vx*x>0)||
                (y && !x && !tail.vx && tail.vy*y>0)) &&
               std::abs(tail.vx+x)<=3200 && std::abs(tail.vy+y)<=3200){
                tail.vx+=x;tail.vy+=y;++merged;return;
            }
        }
        if(pending.size()>=64){++lost;return;}
        pending.push_back({"",false,x,y});
        ready.notify_one();
    }
    void close(){
        std::lock_guard<std::mutex> guard(mutex);
        pending.clear();done=true;ready.notify_all();
    }
    void run(unsigned port){
        try{
            Local c(port);
            bool button=false;
            for(;;){
                std::unique_lock<std::mutex> guard(mutex);
                ready.wait(guard,[this]{return !pending.empty()||done;});
                if(done){
                    guard.unlock();
                    if(button)c.call(L"/api/hid",{},R"({"kind":"release","mask":0,"x":0.5,"y":0.5})");
                    return;
                }
                auto x=std::move(pending.front());pending.pop_front();guard.unlock();
                if(x.vx||x.vy){
                    char packet[144];
                    std::snprintf(packet,sizeof packet,R"({"kind":"wheel","dx":%.6f,"dy":%.6f})",x.vx/800.,x.vy/800.);
                    x.json=packet;
                }
                if(x.json.find("\"press\"")!=x.json.npos)button=true;
                try{
                    auto reply=c.call(L"/api/hid",{},x.json);
                    if(reply.code!=204)throw std::runtime_error("input not accepted");
                    ++ack;wheelSent+=x.vy;
                    if(x.json.find("\"release\"")!=x.json.npos)button=false;
                }catch(...){
                    ++lost;
                    if(button){
                        try{button=c.call(L"/api/hid",{},R"({"kind":"release","mask":0,"x":0.5,"y":0.5})").code!=204;}catch(...){}
                    }
                    std::lock_guard<std::mutex> l(mutex);pending.clear();
                }
            }
        }catch(...){++lost;}
    }
};
RECT fit(LONG w,LONG h){
    LONG x=w,y=h;
    if(int64_t(w)*height>int64_t(h)*width)x=LONG(int64_t(h)*width/height);
    else y=LONG(int64_t(w)*height/width);
    const LONG left=(w-x)/2,top=(h-y)/2;
    return {left,top,left+x,top+y};
}
static bool down(int k){return (GetKeyState(k)&0x8000)!=0;}
struct App {
    HWND hwnd=nullptr, child=nullptr;
    RECT view{},normal{};
    Receiver video;
    Input keys;
    Options opt;
    std::shared_ptr<Pixels> current;
    bool full=false,dirty=false,quit=false;
    unsigned held=0;
    double lastX=.5,lastY=.5;
    bool allowed()const{return !opt.checkPixels&&video.connected.load()&&GetForegroundWindow()==hwnd&&current;}
    void resize(){
        RECT box{};GetClientRect(hwnd,&box);view=fit(box.right,box.bottom);
        if(child)MoveWindow(child,view.left,view.top,view.right-view.left,view.bottom-view.top,TRUE);
        dirty=true;
    }
    void fullscreen(){
        if(!full)GetWindowRect(hwnd,&normal);
        MONITORINFO info{};info.cbSize=sizeof info;
        if(!GetMonitorInfoW(MonitorFromWindow(hwnd,MONITOR_DEFAULTTONEAREST),&info))return;
        const RECT r=full?normal:info.rcMonitor;
        full=!full;
        SetWindowPos(hwnd,HWND_TOP,r.left,r.top,r.right-r.left,r.bottom-r.top,SWP_NOOWNERZORDER|SWP_NOACTIVATE);
        resize();
    }
    void release(){
        if(!held)return;
        held=0;
        if(GetCapture()==hwnd)ReleaseCapture();
        char buffer[160];
        std::snprintf(buffer,sizeof buffer,R"({"kind":"release","mask":0,"x":%.6f,"y":%.6f})",lastX,lastY);
        keys.send(buffer,false,true);
    }
    void mouse(UINT msg,WPARAM w,LPARAM l){
        if(!allowed()){release();return;}
        int x=GET_X_LPARAM(l),y=GET_Y_LPARAM(l);
        const int cw=view.right-view.left,ch=view.bottom-view.top;
        if(!cw||!ch||(!held&&(x<view.left||y<view.top||x>=view.right||y>=view.bottom)))return;
        lastX=std::clamp(double(x-view.left)/cw,0.,.99999);
        lastY=std::clamp(double(y-view.top)/ch,0.,.99999);
        bool motion=msg==WM_MOUSEMOVE;
        if(!motion){
            unsigned mask=(w&MK_LBUTTON?1u:0u)|(w&MK_RBUTTON?2u:0u)|(w&MK_MBUTTON?4u:0u);
            if(!mask){release();return;}
            held=mask;SetCapture(hwnd);
        }
        char buf[172];
        std::snprintf(buf,sizeof buf,R"({"kind":"%s","mask":%u,"x":%.6f,"y":%.6f})",
            motion?"motion":"press",held,lastX,lastY);
        keys.send(buf,motion);
    }
    LRESULT dispatch(HWND h,UINT msg,WPARAM w,LPARAM l){
        switch(msg){
        case WM_SIZE:if(hwnd)resize();return 0;
        case WM_DPICHANGED:{
            const auto* r=reinterpret_cast<const RECT*>(l);
            SetWindowPos(h,nullptr,r->left,r->top,r->right-r->left,r->bottom-r->top,SWP_NOACTIVATE|SWP_NOZORDER);
            return 0;}
        case WM_NCHITTEST:
            if(!full&&down(VK_MENU))return HTCAPTION;
            return HTCLIENT;
        case WM_SETFOCUS:dirty=true;return 0;
        case WM_ACTIVATE:if(LOWORD(w)==WA_INACTIVE)release();return 0;
        case WM_KILLFOCUS:case WM_CANCELMODE:case WM_CAPTURECHANGED:release();return 0;
        case WM_PAINT:{PAINTSTRUCT paint{};auto dc=BeginPaint(h,&paint);FillRect(dc,&paint.rcPaint,(HBRUSH)GetStockObject(BLACK_BRUSH));EndPaint(h,&paint);dirty=true;return 0;}
        case WM_KEYDOWN:case WM_SYSKEYDOWN:{
            if((w==VK_F4&&down(VK_MENU))||(w=='Q'&&down(VK_CONTROL)&&down(VK_MENU))){quit=true;return 0;}
            if(w==VK_F11||(w==VK_RETURN&&down(VK_MENU))){
                if(!(l&(1LL<<30)))fullscreen();
                return 0;
            }
            auto key=keyCode(unsigned(w));
            if(!key||!allowed())break;
            unsigned mods=(down(VK_SHIFT)?2:0)|(down(VK_MENU)?4:0)|(down(VK_CONTROL)?8:0);
            keys.send("{\"kind\":\"chord\",\"key\":"+std::to_string(key)+",\"mods\":"+std::to_string(mods)+"}");
            return 0;}
        case WM_LBUTTONDOWN:case WM_RBUTTONDOWN:case WM_MBUTTONDOWN:
        case WM_LBUTTONUP:case WM_RBUTTONUP:case WM_MBUTTONUP:case WM_MOUSEMOVE:
            mouse(msg,w,l);return 0;
        case WM_MOUSEWHEEL:case WM_MOUSEHWHEEL:{
            if(!allowed())return 0;
            const int delta=std::clamp(int(GET_WHEEL_DELTA_WPARAM(w)),-320,320);
            keys.wheel(msg==WM_MOUSEHWHEEL?delta:0,msg==WM_MOUSEWHEEL?-delta:0);return 0;}
        case WM_CLOSE:quit=true;return 0;
        case WM_DESTROY:quit=true;return 0;
        case WM_CONTEXTMENU:return 0;
        }
        return DefWindowProcW(h,msg,w,l);
    }
    static LRESULT CALLBACK proc(HWND h,UINT m,WPARAM w,LPARAM l){
        auto* app=reinterpret_cast<App*>(GetWindowLongPtrW(h,GWLP_USERDATA));
        if(m==WM_NCCREATE){
            app=static_cast<App*>(reinterpret_cast<CREATESTRUCTW*>(l)->lpCreateParams);
            SetWindowLongPtrW(h,GWLP_USERDATA,reinterpret_cast<LONG_PTR>(app));
        }
        return app?app->dispatch(h,m,w,l):DefWindowProcW(h,m,w,l);
    }
    static LRESULT CALLBACK panelProc(HWND h,UINT m,WPARAM w,LPARAM l){
        if(m==WM_NCHITTEST)return HTTRANSPARENT;
        if(m==WM_ERASEBKGND)return 1;
        if(m==WM_PAINT){
            PAINTSTRUCT p{};BeginPaint(h,&p);EndPaint(h,&p);
            auto* a=reinterpret_cast<App*>(GetWindowLongPtrW(GetParent(h),GWLP_USERDATA));
            if(a)a->dirty=true;
            return 0;
        }
        return DefWindowProcW(h,m,w,l);
    }
    void create(){
        SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
        auto instance=GetModuleHandleW(nullptr);
        WNDCLASSEXW wc{};wc.cbSize=sizeof wc;wc.lpfnWndProc=proc;wc.hInstance=instance;
        wc.hCursor=LoadCursorW(nullptr,IDC_ARROW);wc.lpszClassName=L"WSM.Direct.Window";
        wc.hbrBackground=(HBRUSH)GetStockObject(BLACK_BRUSH);
        ok(RegisterClassExW(&wc)!=0,"window class");
        wc.lpfnWndProc=panelProc;wc.lpszClassName=L"WSM.Direct.Panel";wc.hbrBackground=nullptr;
        ok(RegisterClassExW(&wc)!=0,"panel class");
        RECT work{};ok(SystemParametersInfoW(SPI_GETWORKAREA,0,&work,0),"work area");
        const LONG w=work.right-work.left,h=work.bottom-work.top;
        auto r=fit(std::min<long>(1280,w*9/10),std::min<long>(800,h*9/10));
        const int dx=r.right-r.left,dy=r.bottom-r.top;
        hwnd=CreateWindowExW(WS_EX_APPWINDOW,L"WSM.Direct.Window",L"WSM | macOS - MetalD3D",
            WS_POPUP|WS_CLIPCHILDREN,work.left+(w-dx)/2,work.top+(h-dy)/2,dx,dy,nullptr,nullptr,instance,this);
        ok(hwnd!=nullptr,"borderless window");
        child=CreateWindowExW(0,L"WSM.Direct.Panel",L"",WS_CHILD|WS_VISIBLE,0,0,dx,dy,hwnd,nullptr,instance,nullptr);
        ok(child!=nullptr,"surface child");
        resize();
    }
    void pump(){
        MSG m{};
        while(PeekMessageW(&m,nullptr,0,0,PM_REMOVE)){
            if(m.message==WM_QUIT)quit=true;
            else {TranslateMessage(&m);DispatchMessageW(&m);}
        }
    }
    int run(){
        if(!opt.offscreen)create();
        Presenter screen(hwnd,child,opt.checkPixels,opt.offscreen,opt.adreno);
        std::wprintf(L"adapter=%ls hardware=1 output=%ls format=BGRA8 size=1280x800 mode=%ls\n",
            screen.adapter.c_str(),opt.offscreen?L"offscreen":L"borderless flip-discard",
            opt.pattern?L"pattern":opt.raw?L"direct":L"JPEG-patches");
        std::fflush(stdout);
        if(opt.pattern){
            if(hwnd){
                if((GetWindowLongPtrW(hwnd,GWL_STYLE)&WS_CAPTION)!=0 || IsWindowVisible(hwnd))
                    throw std::runtime_error("test window must be hidden and captionless");
                fullscreen();pump();fullscreen();pump();
                if(full||IsWindowVisible(hwnd))throw std::runtime_error("unexpected visibility");
            }
            Pixels p(frameSize);
            for(unsigned f=0;f<opt.limit;f++){
                for(size_t j=0;j<frameSize;j+=4){
                    p[j]=uint8_t((j/4+f*79)%256);
                    p[j+1]=uint8_t((j/pitch+f*47)%256);
                    p[j+2]=uint8_t(((j/4)^f)%256);p[j+3]=255;
                }
                screen.put(p);pump();
            }
        }else{
            const auto start=GetTickCount64();auto last=start;
            bool shown=false;unsigned sent=0;uint64_t lastSeq=0;
            std::thread rx,tx;
            auto shutdown=[&](){
                release();video.stop=true;keys.close();
                if(tx.joinable())tx.join();if(rx.joinable())rx.join();
            };
            try{
                rx=std::thread([&]{video.run(opt);});
                if(!opt.checkPixels)tx=std::thread([&]{keys.run(opt.port);});
                if(!opt.checkPixels){
                    std::wprintf(L"Waiting for an authenticated WSM desktop on 127.0.0.1:%u. F11: fullscreen | Alt+drag: move | Alt+F4: close\n",opt.port);
                    std::fflush(stdout);
                }
                while(!quit&&!video.stop){
                    MsgWaitForMultipleObjects(1,&video.available.h,FALSE,90,QS_ALLINPUT);pump();
                    if(quit)break;
                    bool fresh=false;
                    {
                        std::lock_guard<std::mutex> l(video.lock);
                        if(video.latest){current=std::move(video.latest);lastSeq=video.sequence;fresh=true;}
                    }
                    if(fresh){
                        last=GetTickCount64();
                        if(!opt.checkPixels&&!shown){
                            if(opt.full)fullscreen();
                            ShowWindow(hwnd,SW_SHOWNORMAL);UpdateWindow(hwnd);shown=true;
                        }
                    }
                    if(current&&(fresh||(!opt.checkPixels&&dirty))&&(!hwnd||!IsIconic(hwnd))){
                        dirty=false;
                        screen.put(*current);if(fresh)++sent;
                    }
                    if(opt.limit&&sent>=opt.limit)break;
                    const auto now=GetTickCount64();
                    if(opt.checkPixels && now-start>uint64_t(opt.seconds)*1000)break;
                    if(!opt.checkPixels&&!video.connected&&now-last>(shown?12000ull:240000ull))break;
                    if(!opt.checkPixels&&!shown&&now-start>240000ull)break;
                }
            }catch(...){shutdown();throw;}
            shutdown();
            std::wprintf(L"received=%u drawn=%u superseded=%u patches=%u bytes=%llu last=%llu input_ok=%u input_errors=%u\n",
                video.received,sent,video.dropped,video.patches,(unsigned long long)video.bytes,
                (unsigned long long)lastSeq,keys.ack.load(),keys.lost.load());
            if((opt.limit&&sent<opt.limit)||!sent)throw std::runtime_error(
                    video.error.empty()?"no new desktop frame before timeout":video.error);
        }
        if(opt.checkPixels&&(screen.readbacks!=opt.limit||(!opt.offscreen&&screen.presentCount!=opt.limit)))
            throw std::runtime_error("incomplete window verification");
        std::wprintf(L"PASS Present=%u occluded=%u readbacks=%u matched_bytes=%llu\n",
               screen.presentCount,screen.occluded,screen.readbacks,(unsigned long long)screen.readbacks*frameSize);
        return 0;
    }
    ~App(){if(hwnd)DestroyWindow(hwnd);}
};
}

int wmain(int argc,wchar_t** argv){
    try{
        wsm::App a;
        for(int i=1;i<argc;i++){
            std::wstring k=argv[i];
            if(k==L"--raw")a.opt.raw=true;
            else if(k==L"--jpeg")a.opt.raw=false;
            else if(k==L"--fullscreen")a.opt.full=true;
            else if(k==L"--adreno")a.opt.adreno=true;
            else if(k==L"--offscreen")a.opt.offscreen=true;
            else if(k==L"--self-test"){a.opt.checkPixels=a.opt.pattern=true;a.opt.limit=4;}
            else if(k==L"--check"){a.opt.checkPixels=true;if(!a.opt.limit)a.opt.limit=1;}
            else if(k==L"--matebook"){a.opt.port=8081;a.opt.raw=true;a.opt.adreno=true;}
            else if(k==L"--frames"&&i+1<argc){a.opt.limit=unsigned(wsm::counter(argv[++i]));a.opt.checkPixels=true;}
            else if(k==L"--seconds"&&i+1<argc)a.opt.seconds=unsigned(wsm::counter(argv[++i]));
            else throw std::runtime_error("Use --raw or --jpeg, --matebook, --fullscreen, --self-test, --check, --frames N, --seconds N");
        }
        if((a.opt.offscreen&&!a.opt.checkPixels)||(a.opt.checkPixels&&!a.opt.limit)||a.opt.limit>500||!a.opt.seconds||a.opt.seconds>600)
            throw std::runtime_error("invalid test options");
        return a.run();
    }catch(const std::exception& e){std::fprintf(stderr,"WSM: %s\n",e.what());return 1;}
}
