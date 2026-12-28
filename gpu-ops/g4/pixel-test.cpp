// SPDX-License-Identifier: GPL-3.0-or-later
#include "d3dpipe.h"
int main(int argc,char**argv){
 if(argc<2)return 2;
 try{
  const int W=1280,H=800,N=W*H;
  Pipe gpu(argv[1],N*4,N*4,argc>=3&&atoi(argv[2]));
  unsigned* pixels=(unsigned*)gpu.upload;
  for(unsigned i=0;i<N;++i)pixels[i]=(123456789u*i+73u);
  std::vector<double> times;
  for(int i=0;i<(argc>=4?atoi(argv[3]):35);i++){
    pixels[0]=i;
    double t=ms_now();gpu.run(W,H,W*4,0);
    times.push_back(ms_now()-t);
    unsigned *dest=(unsigned*)gpu.result;
    for(unsigned j=0;j<(i?1u:N);j++){
      unsigned a=j?(123456789u*j+73u):i;
      unsigned expected=0xff000000|((a&255)<<16)|(a&0xff00)|((a>>16)&255);
      if(dest[j]!=expected){fprintf(stderr,"bad pixel j=%u got=%08x expected=%08x\n",j,dest[j],expected);return 5;}
    }
  }
  std::sort(times.begin(),times.end());
  printf("ADRENO_CS_PASS dispatches=%zu pixels=%d direct=%d median=%.3fms p95=%.3fms fence=%llu\n",times.size(),N,gpu.direct,times[times.size()/2],times[times.size()*95/100],(unsigned long long)gpu.at);
 }catch(const std::exception& e){fprintf(stderr,"fail: %s\n",e.what());return 1;}
}
