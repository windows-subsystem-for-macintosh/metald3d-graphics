// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
enum md_event { MD_BEGIN = 0, MD_DRAW = 1, MD_AFTER = 2, MD_FLUSH = 3, MD_END = 4, MD_DESTROY = 5, MD_READ_GUARD=6, MD_CLEAR_GUARD=7 };
enum md_result { MD_ABORT = -1, MD_FALLBACK = 0, MD_TAKEN = 1, MD_COMPARE = 2, MD_SEGMENTED=3 };
enum md_version { MD_ABI = 0x03050003 };
enum md_filter { MD_POINT = 0, MD_LINEAR = 1 };
struct md_image {
    const uint8_t* base;
    uint32_t width, height, pitch, format, swizzle;
    uint32_t mip_count, stride[16], offset[16];
    uint32_t wrap_s, wrap_t, min_filter, mag_filter, mip_filter;
    float min_lod, max_lod, lod_bias;
    uint32_t anisotropy;
    float border[4];
};
struct md_blend {
    uint32_t enabled, src, dst, op, asrc, adst, aop, mask;
};
struct md_input {
    uint32_t abi, size;
    void* context;
    void (*sync)(void*);
    int (*read)(void*, uint64_t, void*, uint32_t);
    int (*texture)(void*, uint64_t, uint64_t, int, struct md_image*);
    int (*vertices)(void*, float*, uint32_t, uint32_t);
    const char *vs, *ps;
    const uint8_t* push;
    uint32_t push_size, reject, count, first, primitive, indexed;
    uint32_t attributes, cull, ccw, layer, query;
    struct md_blend blend;
    uint32_t left, top, right, bottom;
    float scale[3], translate[3];
    uint8_t* target;
    uint32_t width, height, pitch, format;
    uint32_t load_op, store_op, attachment_first;
    float clear_value[4];
    uint32_t area[4];
    uint32_t revision;
};
typedef int (*md_step_t)(enum md_event, const struct md_input*);
#ifdef __cplusplus
}
#endif
