// SPDX-License-Identifier: GPL-3.0-or-later
// Bounded integration test using the actual native viewer, in its owner's interactive session.
// Input is dispatched ONLY to this owned popup, never to another Windows application.
#include "monitor.hpp"
#include <mmsystem.h>
#include <cmath>
#define wmain client_entry
#include "main.cpp"
#undef wmain
#include <sstream>
#include <numeric>

namespace mb {
using namespace wsm;
static double now(){
    LARGE_INTEGER freq,start;
    QueryPerformanceFrequency(&freq); QueryPerformanceCounter(&start);
    return double(start.QuadPart)*1000./double(freq.QuadPart);
}
static void require(bool ok,const char* msg){if(!ok)throw std::runtime_error(msg);}
struct Restore {
    Monitor mon;
    DEVMODEW original{};
    bool changed=false;
    std::ostream& log;
    Restore(Monitor screen,std::ostream &out):mon(screen),log(out){
        original.dmSize=sizeof original;
        require(!!EnumDisplaySettingsW(mon.device.c_str(),ENUM_CURRENT_SETTINGS,&original),"original display mode");
    }
    void select(){
        if(original.dmDisplayFrequency==120||mon.maxHz<120)return;
        DEVMODEW dm=original;
        dm.dmFields=DM_DISPLAYFREQUENCY;dm.dmDisplayFrequency=120;
        const LONG trial=ChangeDisplaySettingsExW(mon.device.c_str(),&dm,nullptr,CDS_TEST,nullptr);
        log<<"test120="<<trial<<std::endl;
        if(trial!=DISP_CHANGE_SUCCESSFUL)return;
        const LONG apply=ChangeDisplaySettingsExW(mon.device.c_str(),&dm,nullptr,CDS_FULLSCREEN,nullptr);
        changed=apply==DISP_CHANGE_SUCCESSFUL;
        log<<"apply120="<<apply<<std::endl;
        if(changed)Sleep(1200);
    }
    void restore(){
        if(changed){
            DEVMODEW dm=original;dm.dmFields=DM_DISPLAYFREQUENCY;
            LONG rc=ChangeDisplaySettingsExW(mon.device.c_str(),&dm,nullptr,0,nullptr);
            log<<"restore_result="<<rc<<std::endl;
            if(rc==DISP_CHANGE_SUCCESSFUL)changed=false;
            Sleep(800);
        }
    }
    ~Restore(){restore();SetThreadExecutionState(ES_CONTINUOUS);}
};
struct FrameInfo {
    int x=-1;
    double change=0;
    unsigned colors=0;
};
static FrameInfo inspect(const Pixels& im,Pixels& last){
    FrameInfo ret;
    unsigned longest=0,k=0;
    for(unsigned i=0;i<width;i+=2){
        auto p=im.data()+pitch*162+i*4;
        if(std::min({p[0],p[1],p[2]})>205){
            ++k;
            if(k>longest){ret.x=int(i)-int((k-1)*2);longest=k;}
        }else k=0;
    }
    if(longest<245)ret.x=-1;
    // Prefer the center of the Finder close button to report real displacement.
    if(longest>=245){
        for(int y: {118,57,56}){
            unsigned total=0,red=0;
            for(unsigned x=23;x<650;x++){
                auto p=im.data()+pitch*y+x*4;
                if(p[2]>192 && p[2]>p[1]+70 && p[1]>43 && p[1]<165 && p[0]>32 &&
                      p[23*4+2]>191 && p[23*4+1]>145 && p[23*4]<145 &&
                      p[46*4+1]>130 && p[46*4+2]<180){total+=x;red++;}
            }
            if(red>=6&&red<=18){ret.x=int(total/red)-26;break;}
        }
    }
    Pixels tmp;
    tmp.reserve(7*144*3);
    for(unsigned y=0;y<144;y++) for(unsigned x=0;x<7;x++){
        auto p=im.data()+(180+y*498/144)*pitch+(180+x*30)*4;
        tmp.insert(tmp.end(),p,p+3);
        ret.colors+=std::max({p[0],p[1],p[2]})-std::min({p[0],p[1],p[2]})>45;
    }
    if(!last.empty())for(size_t i=0;i<tmp.size();++i)ret.change+=std::abs(int(tmp[i])-int(last[i]));
    ret.change/=tmp.size();
    last.swap(tmp);
    return ret;
}
static void png(const std::wstring& file,const Pixels& src){
    ComPtr<IWICImagingFactory> w;
    check(CoCreateInstance(CLSID_WICImagingFactory,nullptr,CLSCTX_INPROC_SERVER,IID_PPV_ARGS(&w)),"wic");
    ComPtr<IWICStream> s;check(w->CreateStream(&s),"stream");
    check(s->InitializeFromFilename(file.c_str(),GENERIC_WRITE),"png file");
    ComPtr<IWICBitmapEncoder> enc;check(w->CreateEncoder(GUID_ContainerFormatPng,nullptr,&enc),"png encoder");
    check(enc->Initialize(s.Get(),WICBitmapEncoderNoCache),"init encoder");
    ComPtr<IWICBitmapFrameEncode> f;check(enc->CreateNewFrame(&f,nullptr),"frame");
    check(f->Initialize(nullptr),"init frame");check(f->SetSize(width,height),"size");
    GUID format=GUID_WICPixelFormat24bppBGR;check(f->SetPixelFormat(&format),"pixel format");
    require(format==GUID_WICPixelFormat24bppBGR,"output pixel format");
    Pixels data(width*height*3);
    for(size_t j=0;j<data.size()/3;j++)std::memcpy(data.data()+j*3,src.data()+j*4,3);
    check(f->WritePixels(height,width*3,UINT(data.size()),data.data()),"png pixels");
    check(f->Commit(),"commit frame");check(enc->Commit(),"commit png");
}
struct Study{
    App app;
    Monitor mon;
    std::ofstream& log;
    std::ofstream frames{"frames.csv"},stats{"statistics.csv"},beats{"heartbeat.csv"},checks{"witness.csv"},trials{"trials.csv"};
    std::unique_ptr<Presenter> gpu;
    std::thread rx,tx;
    double origin=0,nextBeat=0,lastStat=0;
    UINT lastCount=0,lastRefresh=0;
    unsigned n=0,statErrors=0,bad=0;
    uint64_t seq=0;
    int stage=0;
    FrameInfo m;
    Pixels previous;
    bool armed=false;
    Study(Monitor screen,std::ofstream& stream):mon(screen),log(stream){
        app.opt.port=8081;app.opt.raw=app.opt.adreno=true;
        frames<<"ms,stage,seq,id,x,diff,colors,present_ms,occluded\n";
        stats<<"ms,id,refresh,sync,syncqpc\n";
        beats<<"ms,seq,fresh,visible,foreground,internal,connected,errors,acked,occluded,received,dropped\n";
        trials<<"name,stage,begin,end,sent,ack0,ack1,lost0,lost1\n";
        checks<<"ms,label,mae,over8,pixels,seq\n";
        for(std::ostream* s : {&frames,&stats,&beats,&checks,&trials})*s<<std::fixed<<std::setprecision(4);
    }
    ~Study(){
        app.release();app.video.stop=true;app.keys.close();
        if(tx.joinable())tx.join();
        if(rx.joinable())rx.join();
        if(gpu)log<<"retired="<<gpu->presentCount<<" occluded="<<gpu->occluded<<" stats_errors="<<statErrors<<" bad_heartbeats="<<bad
                 <<" acked="<<app.keys.ack.load()<<" input_failures="<<app.keys.lost.load()<<" wheel="<<app.keys.wheelEvents.load()
                 <<" merges="<<app.keys.merged.load()<<" wheel_in="<<app.keys.wheelIn.load()<<" wheel_out="<<app.keys.wheelSent.load()<<std::endl;
        gpu.reset();
    }
    bool correct(){
        return MonitorFromWindow(app.hwnd,MONITOR_DEFAULTTONULL)==mon.screen && gpu->onOutput(mon.screen)
            && IsWindowVisible(app.hwnd)&&!IsIconic(app.hwnd);
    }
    void tick(int sleep=3){
        MsgWaitForMultipleObjects(1,&app.video.available.h,FALSE,DWORD(sleep),QS_ALLINPUT);app.pump();
        require(!app.quit && !app.video.stop && GetFileAttributesW(L"finish")==INVALID_FILE_ATTRIBUTES,"operator stop");
        bool fresh=false;
        unsigned recv=0,drop=0;
        {
            std::lock_guard<std::mutex> guard(app.video.lock);
            if(app.video.latest){app.current=std::move(app.video.latest);seq=app.video.sequence;fresh=true;}
            recv=app.video.received;drop=app.video.dropped;
        }
        if(fresh || (app.dirty && app.current)){
            app.dirty=false;
            const double start=now();
            gpu->put(*app.current);
            const double t=now();
            if(fresh){
                ++n;
                m=inspect(*app.current,previous);
                frames<<t-origin<<','<<stage<<','<<seq<<','<<gpu->presentId()<<','<<m.x<<','<<m.change<<','<<m.colors<<','<<t-start<<','<<gpu->occluded<<'\n';
            }
        }
        double t=now();
        if(n && t-lastStat>=2){
            lastStat=t;
            DXGI_FRAME_STATISTICS st{};
            auto hr=gpu->stats(st);
            if(SUCCEEDED(hr)){
                if(st.PresentCount!=lastCount||st.PresentRefreshCount!=lastRefresh){
                    lastCount=st.PresentCount;lastRefresh=st.PresentRefreshCount;
                    stats<<t-origin<<','<<st.PresentCount<<','<<st.PresentRefreshCount<<','<<st.SyncRefreshCount<<','<<st.SyncQPCTime.QuadPart<<'\n';
                }
            }else if(statErrors++==0)log<<"statistics_HRESULT="<<std::hex<<static_cast<unsigned long>(hr)<<std::dec<<std::endl;
        }
        if(armed && t>=nextBeat){
            bool front=GetForegroundWindow()==app.hwnd;
            bool visible=IsWindowVisible(app.hwnd)&&!IsIconic(app.hwnd);
            bool on=correct();
            if(!front||!visible||!on||!app.video.connected)++bad;
            beats<<t-origin<<','<<seq<<','<<n<<','<<visible<<','<<front<<','<<on<<','<<app.video.connected.load()<<','<<app.keys.lost.load()<<','<<app.keys.ack.load()<<','<<gpu->occluded<<','<<recv<<','<<drop<<std::endl;
            nextBeat=t+980.;
            frames.flush();stats.flush();
            require(visible && on && app.video.connected,"window/session unavailable");
        }
    }
    void wait(double ms){
        const double end=now()+ms;
        while(now()<end)tick(ms<50?1:6);
    }
    void start(){
        app.create();
        const int x=(mon.rect.left+mon.rect.right-int(width))/2,y=(mon.rect.top+mon.rect.bottom-int(height))/2;
        SetWindowPos(app.hwnd,nullptr,x,y,width,height,SWP_NOZORDER|SWP_NOACTIVATE);
        app.resize();
        require(!(GetWindowLongPtrW(app.hwnd,GWL_STYLE)&WS_CAPTION),"not borderless");
        gpu=std::make_unique<Presenter>(app.hwnd,app.child,false,false,true);
        std::string name(gpu->adapter.begin(),gpu->adapter.end());
        log<<"GPU="<<name<<" flip=discard buffers=2 queue=direct WSM=BGRA8 port=8081"<<std::endl;
        origin=now();
        rx=std::thread([this]{app.video.run(app.opt);});
        tx=std::thread([this]{app.keys.run(8081);});
        for(int i=0;i<240;i++){
            {std::lock_guard<std::mutex> guard(app.video.lock);if(app.video.latest)break;}
            Sleep(100);
        }
        require(app.video.connected,"no desktop");
        ShowWindow(app.hwnd,SW_SHOW);UpdateWindow(app.hwnd);
        SetForegroundWindow(app.hwnd);
        wait(1200);
        log<<"visible="<<bool(IsWindowVisible(app.hwnd))<<" foreground="<<(GetForegroundWindow()==app.hwnd)
           <<" internal="<<correct()<<" seq="<<seq<<" id="<<lastCount<<std::endl;
        require(app.current && correct(),"no internal output");
        RECT client{};GetClientRect(app.child,&client);
        require(client.right==width && client.bottom==height,"not 1:1");
        initialFocus();
        origin=now();armed=true;nextBeat=0;tick();
    }
    void initialFocus(){
        if(app.allowed())return;
        require(correct() && app.video.connected && app.current && witness("pre-focus",false),"cannot verify popup");
        POINT old{},p{94,560};
        GetCursorPos(&old);ClientToScreen(app.child,&p);
        require(GetAncestor(WindowFromPoint(p),GA_ROOT)==app.hwnd,"focus position not owned");
        for(int key:{VK_LBUTTON,VK_RBUTTON,VK_SHIFT,VK_CONTROL,VK_MENU,VK_LWIN,VK_RWIN})
            require(!(GetAsyncKeyState(key)&0x8000),"keyboard or button busy");
        require(!!SetCursorPos(p.x,p.y),"focus move");
        wait(75);
        POINT cur{};GetCursorPos(&cur);
        require(cur.x==p.x&&cur.y==p.y && GetAncestor(WindowFromPoint(p),GA_ROOT)==app.hwnd,"cursor changed");
        INPUT events[2]={};
        events[0].type=events[1].type=INPUT_MOUSE;
        events[0].mi.dwFlags=MOUSEEVENTF_LEFTDOWN;events[1].mi.dwFlags=MOUSEEVENTF_LEFTUP;
        const auto sent=SendInput(2,events,sizeof(INPUT));
        wait(350);
        GetCursorPos(&cur);if(cur.x==p.x&&cur.y==p.y)SetCursorPos(old.x,old.y);
        log<<"focus_click="<<sent<<" active="<<app.allowed()<<std::endl;
        require(app.allowed(),"please activate the WSM window");
        wait(520);
    }
    void point(UINT action,int x,int y,WPARAM buttons=0){
        require(app.allowed()&&correct(),"input target lost");
        SendMessageW(app.hwnd,action,buttons,MAKELPARAM(x,y));
    }
    void click(int x,int y,bool right=false){
        point(WM_MOUSEMOVE,x,y);wait(130);
        point(right?WM_RBUTTONDOWN:WM_LBUTTONDOWN,x,y,right?MK_RBUTTON:MK_LBUTTON);wait(95);
        point(right?WM_RBUTTONUP:WM_LBUTTONUP,x,y);wait(920);
    }
    void key(int vk,bool ctrl=false,bool shift=false){
        require(app.allowed()&&correct(),"keyboard target lost");
        BYTE old[256]{},local[256]{};
        require(!!GetKeyboardState(old),"keyboard state");
        local[VK_CONTROL]=ctrl?128:0;local[VK_SHIFT]=shift?128:0;
        require(!!SetKeyboardState(local),"thread keys");
        SendMessageW(app.hwnd,WM_KEYDOWN,vk,1);SendMessageW(app.hwnd,WM_KEYUP,vk,LPARAM(0xC0000001u));
        SetKeyboardState(old);wait(100);
    }
    bool witness(const std::string& label,bool save=true){
        require(app.current&&correct(),"no witness");
        POINT pos{};ClientToScreen(app.child,&pos);
        for(unsigned i=0;i<9;i++){
            POINT p{pos.x+10+int(i%3)*630,pos.y+10+int(i/3)*390};
            if(GetAncestor(WindowFromPoint(p),GA_ROOT)!=app.hwnd){log<<"covered at "<<label<<std::endl;return false;}
        }
        HDC src=GetDC(nullptr),dst=CreateCompatibleDC(src);
        BITMAPINFO bi{};bi.bmiHeader.biSize=sizeof(BITMAPINFOHEADER);
        bi.bmiHeader.biWidth=width;bi.bmiHeader.biHeight=-LONG(height);
        bi.bmiHeader.biPlanes=1;bi.bmiHeader.biBitCount=32;
        void* raw=nullptr;HBITMAP bm=CreateDIBSection(dst,&bi,DIB_RGB_COLORS,&raw,nullptr,0);
        require(bm&&raw,"screen sample");
        auto old=SelectObject(dst,bm);
        BOOL copied=BitBlt(dst,0,0,width,height,src,pos.x,pos.y,SRCCOPY|CAPTUREBLT);
        GdiFlush();
        uint64_t sum=0,over=0;
        for(unsigned i=0;i<frameSize;i+=4){
            unsigned peak=0;
            for(unsigned j=0;j<3;j++){
                auto diff=unsigned(std::abs(int(app.current->at(i+j))-int(static_cast<BYTE*>(raw)[i+j])));
                sum+=diff;peak=std::max(peak,diff);
            }
            over+=peak>8;
        }
        SelectObject(dst,old);DeleteObject(bm);DeleteDC(dst);ReleaseDC(nullptr,src);
        require(!!copied,"desktop read");
        double mae=double(sum)/(width*height*3);
        checks<<now()-origin<<','<<label<<','<<mae<<','<<over<<','<<width*height<<','<<seq<<std::endl;
        log<<"screen="<<label<<" mae="<<mae<<" over8="<<over<<" seq="<<seq<<" id="<<lastCount<<std::endl;
        // Store ONLY our own WSM texture and only if it matches the screen. No desktop captures.
        const bool match=mae<3 && over<width*height/25;
        if(match&&save)png(std::wstring(label.begin(),label.end())+L".png",*app.current);
        return match;
    }
    void stable(std::string label,bool save=true){
        for(int i=0;i<4;i++){wait(380);if(witness(label,save))return;}
        throw std::runtime_error("cannot confirm screen content");
    }
    void scenario(bool test);
    void block(int k,bool scroll,double duration);
    void safari(bool first);
    void finder();
};
}
int WINAPI wWinMain(HINSTANCE,HINSTANCE,PWSTR args,int){
    using namespace mb;
    std::ofstream log("result.txt");
    try{
        SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
        DWORD sid=0;ProcessIdToSessionId(GetCurrentProcessId(),&sid);
        log<<"session="<<sid<<" console="<<WTSGetActiveConsoleSessionId()<<std::endl;
        require(sid&&sid==WTSGetActiveConsoleSessionId(),"not console session");
        auto panel=internalPanel(log);
        if(!wcscmp(args,L"--inventory")){log<<"PASS inventory"<<std::endl;return 0;}
        check(CoInitializeEx(nullptr,COINIT_MULTITHREADED),"COINIT");
        Restore r(panel,log);
        SetThreadExecutionState(ES_CONTINUOUS|ES_DISPLAY_REQUIRED);
        if(wcscmp(args,L"--test"))r.select();
        log<<"active"<<std::endl;
        auto actual=internalPanel(log);
        {
            struct Period {Period(){timeBeginPeriod(1);}~Period(){timeEndPeriod(1);}} period;
            Study study(actual,log);study.start();study.scenario(!wcscmp(args,L"--test"));
        }
        r.restore();
        log<<"restored"<<std::endl;internalPanel(log);
        log<<"PASS"<<std::endl;return 0;
    } catch(const std::exception& e){log<<"ERROR: "<<e.what()<<std::endl;return 1;}
}
void mb::Study::finder(){
    key('H',true,true);wait(1400);
    for(int i=0;i<20&&m.x<0;i++)wait(300);
    log<<"finder_x="<<m.x<<std::endl;
    require(m.x>=130&&m.x<363,"unexpected Finder placement");
}
void mb::Study::safari(bool first){
    click(490,750);
    point(WM_MOUSEMOVE,620,450);wait(first?4800:1500);
    if(first){
        key('L',true);wait(500);
        for(char ch:std::string("http://127.0.0.1:8787/")){
            if(ch==':')key(VK_OEM_1,false,true);
            else if(ch=='/')key(VK_OEM_2);
            else if(ch=='.')key(VK_OEM_PERIOD);
            else key(ch>='a'&&ch<='z'?ch-32:ch);
        }
        wait(320);key(VK_RETURN);wait(2600);
    }
    for(int i=0;i<26;i++){
        const BYTE* p=app.current->data()+112*pitch+680*4;
        if(p[2]<40 && p[1]<55 && p[0]>50 && p[0]<88 && m.colors>90)return;
        wait(300);
    }
    stable("page-unexpected");
    throw std::runtime_error("local test page not recognized");
}
void mb::Study::block(int k,bool scroll,double duration){
    int center=0,y=0,amplitude=0;
    if(scroll){
        point(WM_MOUSEMOVE,620,460);key(VK_HOME);wait(1300);
        auto p=app.current->data()+112*pitch+680*4;
        require(p[2]<40 && p[1]<55 && p[0]>50 && p[0]<88 && m.colors>90,"test stripe missing");
    }else{
        require(m.x>125&&m.x<365,"title bar missing");
        bool big=m.x<250;center=m.x+(big?450:330);y=big?118:56;amplitude=big?138:222;
        point(WM_MOUSEMOVE,center,y);wait(230);point(WM_LBUTTONDOWN,center,y,MK_LBUTTON);wait(300);
    }
    const double start=now();
    unsigned events=0,ack=app.keys.ack,fail=app.keys.lost;
    unsigned begin=n;
    const double step=1000./(scroll?60.:120.);
    stage=k;
    try{
        while(now()<start+duration){
            if(now()>=start+events*step){
                if(scroll)point(WM_MOUSEWHEEL,620,460,MAKEWPARAM(0,WORD(-48)));
                else {
                    int dx=int(std::lround(amplitude*std::sin(3.141592653589793*(now()-start)*.001)));
                    point(WM_MOUSEMOVE,center+dx,y,MK_LBUTTON);
                }
                ++events;
            }
            tick(1);
        }
    }catch(...){app.release();throw;}
    double finish=now();
    stage=0;
    if(!scroll){
        point(WM_MOUSEMOVE,center,y,MK_LBUTTON);wait(520);point(WM_LBUTTONUP,center,y);
    }
    wait(920);
    trials<<(scroll?"safari":"finder")<<','<<k<<','<<start-origin<<','<<finish-origin<<','<<events<<','<<ack<<','<<app.keys.ack<<','<<fail<<','<<app.keys.lost<<std::endl;
    log<<"block="<<k<<" app="<<(scroll?"safari":"finder")<<" elapsed="<<finish-start<<" events="<<events
       <<" fresh_inc_settle="<<n-begin<<" position="<<m.x<<" lost="<<app.keys.lost<<std::endl;
    require(n>begin+6 && app.keys.lost==fail,"motion or input failure");
    if(scroll)require(app.keys.wheelIn==app.keys.wheelSent,"wheel not retired");
}
void mb::Study::scenario(bool shortRun){
    const BYTE *first=app.current->data()+112*pitch+680*4;
    if(first[2]<40 && first[1]<55 && first[0]>50 && first[0]<88){key('H',true);wait(1100);}
    click(354,750);wait(850);
    finder();stable("home");
    click(458,222,true);stable("menu");
    key(VK_ESCAPE);wait(700);stable("escape");
    key('G',true,true);wait(1200);for(char c:std::string("WSM27"))key(c);
    wait(580);stable("keyboard");key(VK_ESCAPE);wait(700);finder();
    if(shortRun){block(1,false,4000);stable("pilot-end");return;}
    int k=0;
    const double times[]={0,180000,360000,534000};
    unsigned pulse=0;
    for(unsigned cycle=0;cycle<4;++cycle){
        while(now()-origin<times[cycle]){
            wait(std::min(5000.,times[cycle]-(now()-origin)));
            if(now()-origin>=30000.*(pulse+1)){
                ++pulse;stable("hold-"+std::to_string(pulse),false);
            }
        }
        log<<"cycle="<<cycle<<" elapsed_s="<<(now()-origin)/1000.<<std::endl;
        finder();
        for(int i=0;i<2;i++)block(++k,false,6000);
        stable("finder-"+std::to_string(cycle),cycle==0||cycle==3);
        safari(cycle==0);
        if(!cycle)stable("safari-top");
        for(int i=0;i<2;i++)block(++k,true,6000);
        stable("safari-"+std::to_string(cycle),cycle==0||cycle==3);
        if(cycle==3)key('Q',true);else key('H',true);
        wait(1700);finder();
    }
    while(now()-origin<601000.)wait(500);
    click(448,248,true);stable("idle-menu");key(VK_ESCAPE);wait(650);stable("idle-return");
    log<<"desktop_ms="<<now()-origin<<" frames="<<n<<" last="<<seq<<" statsId="<<lastCount<<std::endl;
    require(bad==0&&app.keys.lost==0&&gpu->occluded==0,"continuity failure");
}
