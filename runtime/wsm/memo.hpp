// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "scheduling.hpp"
#include <list>

namespace wsm {
// A short-lived cache of *retired* GPU outputs for small independent layers.
// Its identity is the entire immutable set of inputs, not an address or a hash.
// A lookup cannot be counted as a hardware or software draw. No disk writes.
class LayerCache {
    static constexpr unsigned limit = 32u << 20, maxInput = 1536u << 10;
    struct Entry {
        std::string key, pixels;
        size_t size() const {
            return key.size() + pixels.size();
        }
    };
    std::list<Entry> entries;
    size_t used = 0;
    std::string key;
    void add(const void* data, size_t n) {
        key.append(static_cast<const char*>(data), n);
    }
    void rows(const uint8_t* base, unsigned pitch, unsigned w, unsigned h) {
        if (pitch == w)
            add(base, size_t(w) * h);
        else
            for (unsigned j = 0; j < h; j++)
                add(base + size_t(j) * pitch, w);
    }
    bool encode(const std::vector<Draw>& batch) {
        if (batch.empty() || batch.size() > 16)
            return false;
        const auto& m = batch[0].meta;
        const size_t pixels = size_t(m.width) * m.height * 4;
        if (pixels > 384 * 1024 || !m.target || m.pitch < m.width * 4)
            return false;
        key.clear();
        const uint32_t dims[] = {m.width, m.height, m.format, uint32_t(batch.size())};
        add(dims, sizeof dims);
        rows(m.target, m.pitch, m.width * 4, m.height);
        for (const auto& d : batch) {
            const auto& i = d.meta;
            if (!same(m, i) || d.material.previous || d.linked || i.query || !d.vs || !d.ps ||
                d.vertices.size() != size_t(i.count) * 16)
                return false;
            if (d.vs->key.size() != 64 || d.ps->key.size() != 64)
                return false;
            add(d.vs->key.data(), 64);
            add(d.ps->key.data(), 64);
            const uint32_t meta[] = {i.count,
                                     i.primitive,
                                     i.cull,
                                     i.ccw,
                                     i.left,
                                     i.top,
                                     i.right,
                                     i.bottom,
                                     i.load_op,
                                     i.store_op,
                                     i.attachment_first,
                                     i.layer,
                                     i.attributes};
            add(meta, sizeof meta);
            add(i.area, sizeof i.area);
            add(&i.blend, sizeof i.blend);
            add(i.clear_value, sizeof i.clear_value);
            add(i.scale, sizeof i.scale);
            add(i.translate, sizeof i.translate);
            add(d.vertices.data(), d.vertices.size() * sizeof(float));
            for (unsigned j = 0; j < 2; j++) {
                auto program = j ? d.ps : d.vs;
                const auto* k = d.material.constants[j];
                if (!program->extent || program->extent > 128)
                    return false;
                add(k, sizeof(*k));
                const auto first = (program->flags & 1) ? k[1] : 0u;
                add(&first, 4);
                add(k + 2, program->extent * 16 - 8);
            }
            for (const auto& t : d.material.textures) {
                unsigned present = t.base != nullptr;
                add(&present, 4);
                if (!present)
                    continue;
                size_t n = span(t);
                if (n == 0 || key.size() + n + sizeof(t) > maxInput)
                    return false;
                auto copy = t;
                copy.base = nullptr;
                add(&copy, sizeof copy);
                for (unsigned j = 0; j < t.mip_count; j++) {
                    unsigned w = std::max(1u, t.width >> j) * bpp(t.format);
                    unsigned h = std::max(1u, t.height >> j);
                    rows(t.base + t.offset[j], t.stride[j], w, h);
                }
            }
            if (key.size() > maxInput)
                return false;
        }
        return true;
    }

  public:
    bool pending = false;
    bool reuse(const std::vector<Draw>& batch) {
        pending = false;
        if (!encode(batch))
            return false;
        const auto& m = batch.front().meta;
        for (auto it = entries.begin(); it != entries.end(); ++it) {
            if (key == it->key) {
                for (unsigned y = 0; y < m.height; y++)
                    memcpy(m.target + size_t(y) * m.pitch, it->pixels.data() + size_t(y) * m.width * 4,
                           m.width * 4);
                entries.splice(entries.begin(), entries, it);
                return true;
            }
        }
        pending = true;
        return false;
    }
    void remember(const md_input& m) {
        if (!pending)
            return;
        pending = false;
        Entry e;
        e.key = std::move(key);
        for (unsigned y = 0; y < m.height; y++)
            e.pixels.append(reinterpret_cast<const char*>(m.target + size_t(y) * m.pitch), m.width * 4);
        used += e.size();
        entries.emplace_front(std::move(e));
        while (used > limit || entries.size() > 192) {
            used -= entries.back().size();
            entries.pop_back();
        }
    }
};
} // namespace wsm
