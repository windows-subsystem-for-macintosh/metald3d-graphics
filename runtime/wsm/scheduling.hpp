// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "guest.hpp"
#include <limits>
namespace wsm {
struct ByteRange {
    uintptr_t begin = 0, end = 0;
    ByteRange() = default;
    ByteRange(const void* p, uint64_t n) {
        auto value = reinterpret_cast<uintptr_t>(p);
        if (!value || !n || n > UINTPTR_MAX - value) {
            // An unrepresentable range aliases everything. Do not guess.
            begin = 0;
            end = UINTPTR_MAX;
            return;
        }
        begin = value;
        end = value + n;
    }
    bool intersects(ByteRange b) const {
        return begin < b.end && b.begin < end;
    }
};
inline ByteRange storage(const md_input& m) {
    return {m.target, uint64_t(m.height) * m.pitch};
}
inline ByteRange texels(const md_image& t, unsigned mip) {
    const auto base = reinterpret_cast<uintptr_t>(t.base);
    if (mip >= 16 || base > UINTPTR_MAX - t.offset[mip])
        return {nullptr, 0};
    return {reinterpret_cast<const void*>(base + t.offset[mip]),
            uint64_t(t.stride[mip]) * std::max(1u, t.height >> mip)};
}
inline bool same(const md_input& a, const md_input& b) {
    return a.target == b.target && a.width == b.width && a.height == b.height && a.pitch == b.pitch &&
           a.format == b.format;
}
struct Produced {
    const uint8_t* base;
    uint32_t w, h, pitch, format;
    bool matches(const md_image& t, unsigned mip) const {
        if (!t.base || mip >= t.mip_count || mip >= 16)
            return false;
        const auto addr = reinterpret_cast<uintptr_t>(t.base);
        return addr <= UINTPTR_MAX - t.offset[mip] &&
               reinterpret_cast<uintptr_t>(base) == addr + t.offset[mip] &&
               w == std::max(1u, t.width >> mip) && h == std::max(1u, t.height >> mip) &&
               pitch == t.stride[mip] && format == t.format;
    }
};
inline Produced described(const md_input& m) {
    return {m.target, m.width, m.height, m.pitch, m.format};
}
struct Schedule {
    bool resident = false;
    std::vector<Produced> prior;
    std::vector<ByteRange> reads, writes;
    size_t outputBytes = 0, inputBytes = 0;
    bool hazard(ByteRange r, bool write) const {
        for (auto v : writes)
            if (r.intersects(v))
                return true;
        if (write)
            for (auto v : reads)
                if (r.intersects(v))
                    return true;
        return false;
    }
    bool dependent(const Draw& draw, bool another) const {
        if (another && hazard(storage(draw.meta), true))
            return true;
        for (auto& image : draw.material.textures) {
            if (!image.base)
                continue;
            for (unsigned i = 0; i < image.mip_count; i++)
                if (hazard(texels(image, i), false)) {
                    if (!resident)
                        return true;
                    bool match = false;
                    for (auto& earlier : prior)
                        if (earlier.matches(image, i)) {
                            match = true;
                            break;
                        }
                    if (!match)
                        return true;
                }
        }
        return false;
    }
    static size_t targetSize(const md_input& m) {
        return align(align(m.width * 4, 256) * m.height, 512);
    }
    bool fits(const Draw& d, bool another, size_t upload, size_t read) const {
        auto bytes = another ? targetSize(d.meta) : 0;
        return outputBytes + bytes <= read && inputBytes + bytes + d.bytes <= upload;
    }
    void add(const Draw& d, bool another) {
        if (another) {
            writes.push_back(storage(d.meta));
            prior.push_back(described(d.meta));
            outputBytes += targetSize(d.meta);
            inputBytes += targetSize(d.meta);
        }
        for (const auto& im : d.material.textures)
            if (im.base)
                for (unsigned i = 0; i < im.mip_count; i++)
                    reads.push_back(texels(im, i));
        inputBytes += d.bytes;
    }
    void reset() {
        prior.clear();
        reads.clear();
        writes.clear();
        inputBytes = outputBytes = 0;
    }
};
} // namespace wsm
