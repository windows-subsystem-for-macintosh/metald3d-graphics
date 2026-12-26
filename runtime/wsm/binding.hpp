// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "md_bridge.h"
#include <array>
#include <cstring>
#include <string>
#include <fstream>
#include <memory>
#include <vector>
#include <cmath>

namespace wsm {
using Words = std::array<uint32_t, 4>;
struct Program {
    std::string key;
    uint32_t attrs = 0, extent = 0, flags = 0;
    bool previous = false, valid = false;
    std::vector<Words> code;
    std::vector<Words> transform;
    Program(const std::string& dir, const std::string& id, bool vs) : key(id) {
        if (id.size() != 64 || id.find_first_not_of("0123456789abcdef") != std::string::npos)
            return;
        std::ifstream f(dir + "/" + id + ".bind", std::ios::binary);
        uint32_t h[8]{};
        if (!f.read((char*)h, sizeof h) || h[0] != 0x31444D57 || h[1] != 1 || h[2] != uint32_t(vs) ||
            h[3] > 4 || !h[4] || h[4] > 128 || h[5] > 4096 || h[6] > 1 || h[7] > 7)
            return;
        attrs = h[3];
        extent = h[4];
        previous = h[6];
        flags = h[7];
        code.resize(h[5]);
        if (!code.empty() && !f.read((char*)code.data(), code.size() * sizeof(Words)))
            return;
        unsigned count[4] = {};
        while (!code.empty() && code.back()[0] == 30) {
            auto op = code.back();
            code.pop_back();
            if (!vs || op[1] > 3 || ++count[op[1]] > 5 || (op[2] != 16 && op[2] >= attrs * 4) ||
                (op[3] != 512 && (op[3] < 4 || op[3] >= extent * 4)))
                return;
            transform.push_back(op);
        }
        if (!transform.empty())
            for (unsigned n : count)
                if (!n)
                    return;
        valid = f.peek() == std::ifstream::traits_type::eof();
    }
};
struct Material {
    uint32_t constants[2][512]{};
    md_image textures[8]{};
    bool previous = false;
};

// The compact binding VM cannot branch, load an arbitrary host address, or
// modify an object. read() validates an entire scalar against the live BDA set.
// All GPU resources are resolved before the call that records this draw.
inline int bind_program(const Program& p, const md_input& in, Material& m, unsigned stage) {
    if (!p.valid || stage > 1 || (p.flags & 1 && in.indexed) || in.push_size > 512 ||
        in.attributes < p.attrs)
        return 10;
    uint64_t a[4096];
    uint32_t at = 0;
    uint32_t* cb = m.constants[stage];
    float orientation = in.scale[1] > 0 ? -1.f : 1.f;
    memcpy(cb, &orientation, 4);
    cb[1] = in.first;
    for (const auto& ins : p.code) {
        uint32_t op = ins[0], x = ins[1], y = ins[2], z = ins[3];
        const uint32_t guard = op >> 16;
        const bool negate = op & 0x8000;
        op &= 0x7fff;
        if (guard) {
            if (guard > at || (op != 18 && op != 19))
                return 11;
            if (bool(a[guard - 1]) == negate) {
                a[at++] = 0;
                continue;
            }
        }
        if (op != 0 && x >= at)
            return 11;
        uint64_t u = x < at ? a[x] : 0, v = y < at ? a[y] : 0, r = 0;
        if ((op >= 4 && op <= 14 && y >= at) || (op == 14 && z >= at) ||
            (op == 18 && y != UINT32_MAX && y >= at) ||
            ((op == 20 || op == 22 || op == 23 || op == 24 || op == 27 || op == 29) && y >= at))
            return 11;
        uint32_t lo = uint32_t(u), b = uint32_t(v);
        switch (op) {
        case 0:
            r = x | (uint64_t(y) << 32);
            break;
        case 1:
            if ((z != 1 && z != 2 && z != 4 && z != 8) || u > 512 || y > 512 || u + y + z > in.push_size)
                return 12;
            memcpy(&r, in.push + u + y, z);
            break;
        case 2:
            if (!u || u > 16)
                return 13;
            r = u << 32;
            break;
        case 3:
            if ((z != 1 && z != 2 && z != 4 && z != 8) || u > UINT64_MAX - y ||
                !in.read(in.context, u + y, &r, z))
                return 14;
            break;
        case 4:
            r = lo | (uint64_t(b) << 32);
            break;
        case 5:
            r = lo + b;
            break;
        case 6:
            r = u + v;
            break;
        case 7:
            r = u < v;
            break;
        case 8:
            r = u != v;
            break;
        case 9:
            r = u == v;
            break;
        case 10:
            r = lo << (b & 31);
            break;
        case 11:
            r = lo >> (b & 31);
            break;
        case 12:
            r = u & v;
            break;
        case 13:
            r = u | v;
            break;
        case 14:
            r = u ? v : a[z];
            break;
        case 15:
            r = u >> 32;
            break;
        case 16:
            r = lo;
            break;
        case 17:
            if (y < 4 || y >= p.extent * 4)
                return 15;
            cb[y] = lo;
            break;
        case 18: {
            if (z >= 7 || stage == 0)
                return 16;
            int ret = in.texture(in.context, u, y == UINT32_MAX ? UINT64_MAX : v, 0, m.textures + z);
            if (ret)
                return 100 + ret;
            break;
        }
        case 19: {
            if (stage == 0)
                return 16;
            int ret = in.texture(in.context, u, UINT64_MAX, 1, m.textures + 7);
            const auto& previous = m.textures[7];
            if (ret)
                return 170 + ret;
            if (previous.base != in.target || previous.width != in.width ||
                previous.height != in.height || previous.pitch != in.pitch)
                return 179;
            m.previous = true;
            break;
        }
        case 20:
            r = lo * b;
            break;
        case 21:
            r = uint64_t(int64_t(int32_t(lo)));
            break;
        case 22:
            r = std::min(lo, b);
            break;
        case 23:
            r = std::max(lo, b);
            break;
        case 24:
            r = int32_t(lo) < int32_t(b);
            break;
        case 25:
            r = 0u - lo;
            break;
        case 26:
            r = ~lo;
            break;
        case 27:
            r = lo >= b;
            break;
        case 28:
            if (y > 1)
                return 17;
            r = (lo >> (y * 16)) & 65535u;
            break;
        case 29:
            r = (lo & 65535u) | (b << 16);
            break;
        default:
            return 18;
        }
        if (at >= 4096)
            return 19;
        a[at++] = r;
    }
    return 0;
}

inline unsigned bpp(unsigned f) {
    switch (f) {
    case 61:
    case 65:
        return 1;
    case 10001:
    case 49:
    case 54:
        return 2;
    case 87:
    case 88:
    case 91:
    case 28:
    case 29:
    case 41:
        return 4;
    case 10:
        return 8;
    default:
        return 0;
    }
}
inline uint32_t align(uint32_t n, uint32_t by) {
    return (n + by - 1u) & ~(by - 1u);
}
inline size_t span(const md_image& v) {
    uint32_t w = v.width, h = v.height;
    size_t size = 0;
    if (!w || !h || w > 8192 || h > 8192 || !v.base || !v.mip_count || v.mip_count > 15 || !bpp(v.format))
        return 0;
    for (unsigned j = 0; j < v.mip_count; j++) {
        const unsigned pitch = w * bpp(v.format);
        if (v.stride[j] < pitch || v.stride[j] > 1u << 22 || v.offset[j] > 1u << 30)
            return 0;
        size += align(align(pitch, 256) * h, 512);
        w = std::max(1u, w >> 1);
        h = std::max(1u, h >> 1);
    }
    return size;
}
} // namespace wsm
