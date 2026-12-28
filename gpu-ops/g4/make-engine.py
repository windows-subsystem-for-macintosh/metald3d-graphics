# SPDX-License-Identifier: GPL-3.0-or-later
from pathlib import Path
p=Path('engine.cpp')
s=Path('evidence/stage1/engine.cpp').read_text()
s=s.replace('    unsigned long space=0;', '''    unsigned long space=0;
    unsigned rx=0,ry=0,rw=W,rh=H;
    bool allow_delta=true;''')
i=s.index('        for(unsigned i=0;i<BLOCKS;i++)blocks')
j=s.index('        stats.encode_ms+=',i)
s=s[:i]+'''        unsigned l=W,t=H,r=0,b=0;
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
'''+s[j:]
s=s.replace('struct Panel {','''static void compress(jpeg_compress_struct& c,uint8_t* pixels,unsigned x,unsigned y0,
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
struct Panel {''')
s=s.replace('int force,void** out,Times* stats','int force,void** out,Times* stats, unsigned* region,void** plane')
s=s.replace('n=p->process(fmt,force!=0);*out=p->jpg;', '''n=p->process(fmt,force!=0);*out=p->jpg;
        region[0]=p->rx;region[1]=p->ry;region[2]=p->rw;region[3]=p->rh;
        *plane=p->dest;''')
s=s.replace('#ifdef WSM_TEST','''// Full-frame consumers (initial load, dropped frames, screenshots) have their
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
#ifdef WSM_TEST''')
s=s.replace('printf("fmt=%u jpeg=%d match=%u pixels\\n",fmt,sz,N);','''if(sz>0){
                    std::vector<unsigned char> full(4*N+65536);
                    int len=wsm_full(gpu.dest,full.data(),full.size());
                    if(len<1)return false;
                    if(force&&(len!=sz||memcmp(full.data(),gpu.jpg,len)))return false;
                    if(!force&&(gpu.rw!=80||gpu.rh!=32))return false;
                }
                printf("fmt=%u jpeg=%d match=%u pixels rect=%ux%u\\\\n",fmt,sz,N,gpu.rw,gpu.rh);''')
p.write_text(s)
