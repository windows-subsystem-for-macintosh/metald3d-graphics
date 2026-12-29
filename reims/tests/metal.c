// SPDX-License-Identifier: GPL-3.0-or-later
// An x86_64 Darwin client of the guest's own Metal.framework.
typedef unsigned long U;
typedef void* Obj;
typedef struct {
    U location, length;
} Range;
extern void* MTLCreateSystemDefaultDevice(void);
extern Obj objc_autoreleasePoolPush(void);
extern void objc_autoreleasePoolPop(Obj);
extern Obj sel_registerName(const char*);
extern void objc_msgSend(void);
extern int puts(const char*);
extern int fflush(void*);
#define send(type, p, s, ...) ((type)objc_msgSend)(p, sel_registerName(s), ##__VA_ARGS__)
#define obj(p, s) send(Obj (*)(Obj, Obj), p, s)
#define msg(s)                                                                                           \
    do {                                                                                                 \
        puts(s);                                                                                         \
        fflush((void*)0);                                                                                \
    } while (0)
int main(void) {
    msg("Metal x86_64: entering client");
    Obj pool = objc_autoreleasePoolPush();
    Obj dev = MTLCreateSystemDefaultDevice();
    if (!dev) {
        msg("no Metal device");
        return 10;
    }
    msg("MTLCreateSystemDefaultDevice returned:");
    msg(send(const char* (*)(Obj, Obj), obj(dev, "name"), "UTF8String"));
    Obj q = obj(dev, "newCommandQueue");
    if (!q)
        return 11;
    Obj buf = send(Obj (*)(Obj, Obj, U, U), dev, "newBufferWithLength:options:", 4096, 0);
    if (!buf)
        return 12;
    unsigned char* mem = send(unsigned char* (*)(Obj, Obj), buf, "contents");
    if (!mem)
        return 13;
    Obj dest = send(Obj (*)(Obj, Obj, U, U), dev, "newBufferWithLength:options:", 4096, 0);
    if (!dest)
        return 14;
    unsigned char* out = send(unsigned char* (*)(Obj, Obj), dest, "contents");
    if (!out)
        return 15;
    for (U j = 0; j < 4096; j++) {
        mem[j] = (unsigned char)(j * 37 + 9);
        out[j] = 0xcd;
    }
    Obj cb = obj(q, "commandBuffer");
    Obj enc = obj(cb, "blitCommandEncoder");
    if (!enc)
        return 16;
    // Odd offsets and sizes: do not lose an edge byte or clobber the guards.
    Range range = {17, 1003};
    send(void (*)(Obj, Obj, Obj, Range, unsigned char), enc, "fillBuffer:range:value:", buf, range, 0xa7);
    send(void (*)(Obj, Obj, Obj, U, Obj, U, U), enc,
         "copyFromBuffer:sourceOffset:toBuffer:destinationOffset:size:", buf, 5UL, dest, 63UL, 3073UL);
    send(void (*)(Obj, Obj), enc, "endEncoding");
    send(void (*)(Obj, Obj), cb, "commit");
    send(void (*)(Obj, Obj), cb, "waitUntilCompleted");
    if (send(U (*)(Obj, Obj), cb, "status") != 4)
        return 17;
    for (U j = 0; j < 4096; j++) {
        unsigned char src = j >= 17 && j < 1020 ? 0xa7 : (unsigned char)(j * 37 + 9);
        if (mem[j] != src)
            return 18;
        unsigned char expected = 0xcd;
        if (j >= 63 && j < 3136) {
            U k = j - 63 + 5;
            expected = k >= 17 && k < 1020 ? 0xa7 : (unsigned char)(k * 37 + 9);
        }
        if (out[j] != expected)
            return 19;
    }
    msg("PASS: guest Metal fill[17:1020] + copy[5:3078]->[63:3136]; 8192/8192 bytes including guards");
    objc_autoreleasePoolPop(pool);
    return 0;
}
