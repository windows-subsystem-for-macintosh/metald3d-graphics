// SPDX-License-Identifier: GPL-3.0-or-later
ByteAddressBuffer inputBuf : register(t0);
RWByteAddressBuffer outputBuf : register(u0);
cbuffer Shape : register(b0) { uint width;uint height;uint stride;uint format; };
uint channel(float x){return x>0?uint(min(x,1.0f)*255.0f+0.5f):0;}
[numthreads(16,16,1)]
void main(uint3 p:SV_DispatchThreadID){
  if(p.x>=width||p.y>=height)return;
  uint addr=p.y*stride+p.x*(format==1?8:4);
  uint value=inputBuf.Load(addr);
  uint rgb=(value&0xff00)|((value>>16)&255)|((value&255)<<16);
  if(format==1){
    rgb=channel(f16tof32(value))|(channel(f16tof32(value>>16))<<8)|(channel(f16tof32(inputBuf.Load(addr+4)))<<16);
  }
  outputBuf.Store(4*(p.y*width+p.x),rgb|0xff000000);
}
