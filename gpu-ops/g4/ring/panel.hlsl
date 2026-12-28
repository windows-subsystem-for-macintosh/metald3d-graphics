// SPDX-License-Identifier: GPL-3.0-or-later
// Native WSM swap to full-range BT.601 4:2:0, packed for jpeg_write_raw_data.
// 8x8 threads per 64x16 region; every thread covers eight columns and two rows.
ByteAddressBuffer source : register(t0);
RWByteAddressBuffer dest : register(u0);
cbuffer Params : register(b0) { uint width; uint height; uint stride; uint mode; };
groupshared uint changed;
uint round8(float v){return v>0?uint(min(v,1.0f)*255.0f+0.5f):0;}
uint rgb24(uint x,uint y){
    bool halfs=(mode&1)!=0;
    uint index=y*stride+(halfs?8:4)*x;
    uint pix=source.Load(index);
    if(!halfs)return pix&0x00ffffff;
    return (round8(f16tof32(pix))<<16)|(round8(f16tof32(pix>>16))<<8)|round8(f16tof32(source.Load(index+4)));
}
int3 unpackRGB(uint pix){return int3((pix>>16)&255,(pix>>8)&255,pix&255);}
uint lumin(int3 rgb){return (19595*rgb.x+38470*rgb.y+7471*rgb.z+32768)>>16;}
uint uval(int3 sum){return clamp(((-11059*sum.x-21709*sum.y+32768*sum.z)+(128<<18)+131071)>>18,0,255);}
uint vval(int3 sum){return clamp(((32768*sum.x-27439*sum.y-5329*sum.z)+(128<<18)+131071)>>18,0,255);}
[numthreads(8,8,1)]
void main(uint3 t:SV_DispatchThreadID,uint3 group:SV_GroupID,uint idx:SV_GroupIndex){
    if(idx==0)changed=0;
    GroupMemoryBarrierWithGroupSync();
    uint n=width*height, x=t.x*8,y=t.y*2;
    bool dirty=(mode&2)!=0;
    if(x<width && y<height){
        uint uv=0,vv=0,y0=0,y1=0,diff=0;
        [unroll] for(uint i=0;i<4;++i){
            uint k=x+2*i;
            uint p0=rgb24(k,y),p1=rgb24(k+1,y),p2=rgb24(k,y+1),p3=rgb24(k+1,y+1);
            uint pos=n*2+(y*width+k)*4;
            uint2 a=uint2(p0,p1), b=uint2(p2,p3);
            uint2 delta=(a^dest.Load2(pos))|(b^dest.Load2(pos+width*4));
            diff|=delta.x|delta.y;
            dest.Store2(pos,a);
            dest.Store2(pos+width*4,b);
            int3 c0=unpackRGB(p0),c1=unpackRGB(p1),c2=unpackRGB(p2),c3=unpackRGB(p3);
            int3 sum=c0+c1+c2+c3;
            uv|=uval(sum)<<(8*i);vv|=vval(sum)<<(8*i);
            y0|=(lumin(c0)|(lumin(c1)<<8))<<(16*(i%2));
            y1|=(lumin(c2)|(lumin(c3)<<8))<<(16*(i%2));
            if(i%2==1){
                dest.Store(y*width+k-2,y0);
                dest.Store((y+1)*width+k-2,y1);
                y0=0;y1=0;
            }
        }
        dest.Store(n+t.y*(width/2)+x/2,uv);
        dest.Store(n+n/4+t.y*(width/2)+x/2,vv);
        if(diff!=0||dirty)InterlockedOr(changed,1);
    }
    GroupMemoryBarrierWithGroupSync();
    if(idx==0)dest.Store(n*3/2+(group.y*((width+63)/64)+group.x)*4,changed);
}
