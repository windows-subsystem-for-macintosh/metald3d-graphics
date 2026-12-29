// SPDX-License-Identifier: GPL-3.0-or-later
// An x86_64 Darwin client of the guest's own Metal.framework.
typedef unsigned long U;
typedef void *Obj;
typedef struct {U location,length;} Range;
extern void *MTLCreateSystemDefaultDevice(void);
extern Obj objc_autoreleasePoolPush(void);
extern void objc_autoreleasePoolPop(Obj);
extern Obj sel_registerName(const char *);
extern void objc_msgSend(void);
extern int puts(const char *);
extern int fflush(void *);
#define send(type,p,s,...) ((type)objc_msgSend)(p,sel_registerName(s),##__VA_ARGS__)
#define obj(p,s) send(Obj(*)(Obj,Obj),p,s)
#define msg(s) do{puts(s);fflush((void*)0);}while(0)
int main(void) {
    msg("Metal x86_64: entering client");
    Obj pool=objc_autoreleasePoolPush();
    Obj dev=MTLCreateSystemDefaultDevice();
    if(!dev){msg("no Metal device");return 10;}
    msg("MTLCreateSystemDefaultDevice returned:");
    msg(send(const char*(*)(Obj,Obj),obj(dev,"name"),"UTF8String"));
    Obj q=obj(dev,"newCommandQueue");
    if(!q)return 11;
    Obj buf=send(Obj(*)(Obj,Obj,U,U),dev,"newBufferWithLength:options:",4096,0);
    if(!buf)return 12;
    unsigned char *mem=send(unsigned char*(*)(Obj,Obj),buf,"contents");
    if(!mem)return 13;
    for(int j=0;j<4096;j++)mem[j]=0;
    Obj cb=obj(q,"commandBuffer");
    Obj enc=obj(cb,"blitCommandEncoder");
    if(!enc)return 14;
    Range range={0,4096};
    send(void(*)(Obj,Obj,Obj,Range,unsigned char),enc,"fillBuffer:range:value:",buf,range,0x5a);
    send(void(*)(Obj,Obj),enc,"endEncoding");
    send(void(*)(Obj,Obj),cb,"commit");
    send(void(*)(Obj,Obj),cb,"waitUntilCompleted");
    if(send(U(*)(Obj,Obj),cb,"status")!=4)return 15;
    for(int j=0;j<4096;j++)if(mem[j]!=0x5a)return 16;
    msg("PASS: guest Metal blit 4096/4096 bytes");
    objc_autoreleasePoolPop(pool);return 0;
}
