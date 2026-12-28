// SPDX-License-Identifier: GPL-3.0-or-later
// ARM64 WSL: Adreno offscreen composition to YCbCr, hardware change detection, native JPEG.
#include "d3dpipe.h"
#define XMD_H
#include <jpeglib.h>
#include <memory>
#include <sys/socket.h>
#include <unistd.h>
#include <cmath>
#include <cerrno>
namespace {
constexpr unsigned W=1280,H=800,N=W*H,BLOCKS=(W/64)*(H/16);
struct Times {
    uint64_t calls,published,dirty,bytes,submits,tick_freq,fmt8,fmt16,errors;
    double recv_ms,dispatch_ms,gpu_ms,encode_ms;
};
static void compress(jpeg_compress_struct& c,uint8_t* pixels,unsigned x,unsigned y0,
                     unsigned width,unsigned height,unsigned char*& bytes,unsigned long& len){
    c.image_width=width;c.image_height=height;
    len=4*N+65536; jpeg_mem_dest(&c,&bytes,&len);
    jpeg_start_compress(&c,TRUE);
    for(unsigned row=y0;row<y0+height;row+=16){
        JSAMPROW y[16],u[8],v[8];JSAMPARRAY rows[3]={y,u,v};
        for(unsigned k=0;k<16;k++)y[k]=pixels+(row+k)*W+x;
        for(unsigned k=0;k<8;k++){u[k]=pixels+N+(row/2+k)*(W/2)+x/2;v[k]=u[k]+N/4;}
        if(jpeg_write_raw_data(&c,rows,16)!=16)throw std::runtime_error("encoder suspended");
    }
    jpeg_finish_compress(&c);
}
struct Panel {
    std::unique_ptr<Pipe> gpu;
    std::vector<unsigned char> cpuIn,cpuOut;
    unsigned char *src,*dest;
    unsigned char *jpg=nullptr;
    unsigned long space=0;
    unsigned rx=0,ry=0,rw=W,rh=H;
    bool allow_delta=true;
    jpeg_compress_struct c{};
    jpeg_error_mgr err{};
    Times stats{};
    Panel(const char* shader,bool usegpu){
        if(usegpu){
            gpu.reset(new Pipe(shader,8*N,6*N,true));
            src=gpu->upload;dest=gpu->result;stats.tick_freq=gpu->freq;
        }else{
            cpuIn.resize(N*8);cpuOut.resize(N*6);src=cpuIn.data();dest=cpuOut.data();
        }
        c.err=jpeg_std_error(&err);jpeg_create_compress(&c);
        space=4*N+65536;jpg=(unsigned char*)malloc(space);
        if(!jpg)throw std::bad_alloc();
        c.image_width=W;c.image_height=H;c.input_components=3;c.in_color_space=JCS_YCbCr;
        jpeg_set_defaults(&c);
        jpeg_set_quality(&c,94,TRUE);
        c.raw_data_in=TRUE;
        c.comp_info[0].h_samp_factor=c.comp_info[0].v_samp_factor=2;
        c.comp_info[1].h_samp_factor=c.comp_info[1].v_samp_factor=1;
        c.comp_info[2].h_samp_factor=c.comp_info[2].v_samp_factor=1;
    }
    ~Panel(){jpeg_destroy_compress(&c);free(jpg);}
    void software(unsigned fmt,bool force){
        uint32_t *prev=(uint32_t*)(dest+N*2),*flags=(uint32_t*)(dest+N*3/2);
        std::fill_n(flags,BLOCKS,force?1u:0u);
        auto channel=[](float x)->unsigned{return x>0?(x>=1?255:unsigned(x*255+.5f)):0;};
        for(unsigned y=0;y<H;y+=2)for(unsigned x=0;x<W;x+=2){
            int R=0,G=0,B=0;
            for(unsigned i:{0u,1u,W,W+1}){
                auto offset=x+y*W+i;unsigned rgb;
                if(fmt==1){
                    __fp16 pix[4];memcpy(pix,src+offset*8,8);
                    rgb=channel(pix[0])<<16|channel(pix[1])<<8|channel(pix[2]);
                }else{memcpy(&rgb,src+offset*4,4);rgb&=0xffffff;}
                unsigned r=rgb>>16,g=rgb>>8&255,b=rgb&255;
                R+=r;G+=g;B+=b;
                dest[offset]=(19595*r+38470*g+7471*b+32768)>>16;
                if(rgb!=prev[offset])flags[y/16*(W/64)+x/64]=1;
                prev[offset]=rgb;
            }
            dest[N+y/2*(W/2)+x/2]=std::clamp(((-11059*R-21709*G+32768*B)+(128<<18)+131071)>>18,0,255);
            dest[N+N/4+y/2*(W/2)+x/2]=std::clamp(((32768*R-27439*G-5329*B)+(128<<18)+131071)>>18,0,255);
        }
    }
    int process(unsigned fmt, bool force=false){
        if(fmt>1)return -1;
        double begin=ms_now();force|=!stats.calls;
        if(gpu){
            gpu->run(W,H,fmt?W*8:W*4,fmt|(force?2:0),64,16);
            stats.gpu_ms+=gpu->gpu_ms;
            stats.submits=gpu->at;
        }else software(fmt,force);
        stats.calls++;
        if(fmt)stats.fmt16++;else stats.fmt8++;
        unsigned blocks=0;
        const uint32_t *flags=(const uint32_t*)(dest+N*3/2);
        unsigned l=W,t=H,r=0,b=0;
        for(unsigned i=0;i<BLOCKS;i++)if(flags[i]){
            unsigned x=i%(W/64)*64,y=i/(W/64)*16;
            l=std::min(l,x);t=std::min(t,y);
            r=std::max(r,x+64);b=std::max(b,y+16);blocks++;
        }
        stats.dirty+=blocks;
        double encoded=ms_now();
        stats.dispatch_ms+=encoded-begin;
        if(!blocks)return 0;
        // Include one extra 4:2:0 MCU for chroma interpolation at internal edges.
        rx=l?l-16:0;ry=t?t-16:0;rw=std::min(W,r+16)-rx;rh=std::min(H,b+16)-ry;
        if(!allow_delta||force||rw*rh>N*3/4){rx=ry=0;rw=W;rh=H;}
        compress(c,dest,rx,ry,rw,rh,jpg,space);
        stats.encode_ms+=ms_now()-encoded;
        stats.bytes+=space;stats.published++;
        return (int)space;
    }
};
}
extern "C" void* wsm_init(const char *shader,int usegpu){
    try{return new Panel(shader,usegpu!=0);}
    catch(const std::exception& e){fprintf(stderr,"WSM G4 init: %s\n",e.what());return nullptr;}
}
extern "C" void wsm_free(Panel* p){delete p;}
extern "C" int wsm_receive(Panel* p,int fd,unsigned fmt,int force,void** out,Times* stats, unsigned* region,void** plane, int slot){
    if(!p||fmt>1||!out||!stats||!region||!plane||slot < -1||slot>=3)return -2;
    double begin=ms_now();
    size_t want=fmt?8*N:4*N;
    for(size_t offset=0;offset<want;){
        ssize_t n=slot<0 ? recv(fd,p->src+offset,want-offset,0) :
            pread(fd,p->src+offset,want-offset,off_t(slot)*8*N+offset);
        if(n<0&&errno==EINTR)continue;
        if(n<=0)return -1;
        offset+=size_t(n);
    }
    p->stats.recv_ms+=ms_now()-begin;
    int n=-3;
    try{n=p->process(fmt,force!=0);*out=p->jpg;
        region[0]=p->rx;region[1]=p->ry;region[2]=p->rw;region[3]=p->rh;
        *plane=p->dest;}
    catch(const std::exception& e){fprintf(stderr,"WSM G4 compute: %s\n",e.what());p->stats.errors++;}
    *stats=p->stats;
    return n;
}
// Full-frame consumers (initial load, dropped frames, screenshots) have their
// own compressor over the immutable YUV copy, never the next dispatch's UAV.
extern "C" int wsm_full(unsigned char* planes,unsigned char* storage,unsigned long capacity){
    if(!planes||!storage||capacity<4*N+65536)return -1;
    jpeg_compress_struct c{};jpeg_error_mgr err{};
    c.err=jpeg_std_error(&err);jpeg_create_compress(&c);
    c.input_components=3;c.in_color_space=JCS_YCbCr;
    jpeg_set_defaults(&c);jpeg_set_quality(&c,94,TRUE);c.raw_data_in=TRUE;
    unsigned char* out=storage;unsigned long len=0;
    compress(c,planes,0,0,W,H,out,len);
    jpeg_destroy_compress(&c);
    return out==storage?(int)len:-2;
}
#ifdef WSM_TEST
int main(int argc,char**argv){
    if(argc<2)return 2;
    try{
        Panel gpu(argv[1],true),ref(nullptr,false);
        for(unsigned fmt=0;fmt<2;fmt++){
            for(unsigned i=0;i<N;i++){
                uint32_t x=i*747796405u+2891336453u;
                if(fmt){
                    __fp16 pix[4]={(__fp16)((x&1023)/1023.f),(__fp16)(((x>>10)&1023)/900.f),(__fp16)((int(x>>20)-30)/4095.f),1};
                    memcpy(ref.src+8*i,pix,8);
                }else memcpy(ref.src+4*i,&x,4);
            }
            auto verify=[&](bool force){
                memcpy(gpu.src,ref.src,fmt?8*N:4*N);
                auto sz=ref.process(fmt,force);
                auto got=gpu.process(fmt,force);
                for(unsigned i=0;i<N*3/2+BLOCKS*4;i++)if(gpu.dest[i]!=ref.dest[i]){
                    fprintf(stderr,"bad plane %u off=%u got=%u want=%u\n",fmt,i,gpu.dest[i],ref.dest[i]);return false;}
                if(sz!=got||memcmp(ref.jpg,gpu.jpg,sz)!=0){fprintf(stderr,"bad jpeg %d %d\n",got,sz);return false;}
                if(sz>0){
                    std::vector<unsigned char> full(4*N+65536);
                    int len=wsm_full(gpu.dest,full.data(),full.size());
                    if(len<1)return false;
                    if(force&&(len!=sz||memcmp(full.data(),gpu.jpg,len)))return false;
                    if(!force&&(gpu.rw!=80||gpu.rh!=32))return false;
                }
                printf("fmt=%u jpeg=%d match=%u pixels rect=%ux%u\n",fmt,sz,N,gpu.rw,gpu.rh);return true;
            };
            if(!verify(true)||!verify(false))return 4;
            if(fmt)memset(ref.src,0,24);else ref.src[15*4]^=0x7f;
            if(!verify(false))return 5;
        }
        for(int j=0;j<(argc>2?atoi(argv[2]):20);++j)gpu.process(1,false);
        printf("ADRENO_PASS count=%llu submitted=%llu ticks=%llu duration=%.4f ms gpu=%.4f ms dispatch=%.4f ms encode=%.4f ms\n",
                (unsigned long long)gpu.stats.calls,(unsigned long long)gpu.stats.submits,(unsigned long long)gpu.stats.tick_freq,
                gpu.stats.gpu_ms,gpu.stats.gpu_ms/gpu.stats.calls,gpu.stats.dispatch_ms/gpu.stats.calls,gpu.stats.encode_ms/gpu.stats.published);
    }catch(const std::exception&e){fprintf(stderr,"engine failure: %s\n",e.what());return 3;}
}
#endif
