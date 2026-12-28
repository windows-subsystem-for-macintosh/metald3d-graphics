// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "binding.hpp"
#include <algorithm>
#include <cstdio>
#include <unordered_map>
#include <map>
#include <stdexcept>

namespace wsm {
struct Draw {
    md_input meta{};
    Material material{};
    std::vector<float> vertices;
    std::vector<uint8_t> prior;
    const Program *vs = nullptr, *ps = nullptr;
    uint64_t bytes = 0;
    std::string pair;
    bool linked = false, dynamic = false;
};
// Resolution uses a detached snapshot of the current bind values. Lifetime of source
// texture memory is limited to the next ordering point on the same queue.
struct Programs {
    std::string dir;
    std::unordered_map<std::string, std::unique_ptr<Program>> map;
    explicit Programs(const std::string& s) : dir(s) {}
    const Program* program(const char* key, bool vs) {
        if (!key || std::strlen(key) != 64)
            return nullptr;
        auto it = map.find(key);
        if (it == map.end()) {
            if (map.size() >= 4096)
                return nullptr;
            auto p = std::make_unique<Program>(dir, key, vs);
            it = map.emplace(key, std::move(p)).first;
        }
        return it->second->valid ? it->second.get() : nullptr;
    }
    int prepare(Draw& d, const md_input& in) {
        if (in.reject)
            return int(in.reject);
        if (in.format != 28 && in.format != 87)
            return 21;
        if (in.width > 2560 || in.height > 1600 || in.pitch < in.width * 4 || !in.target)
            return 22;
        if (!in.count || in.count > 8192 || (in.primitive != 4 && in.primitive != 5))
            return 23;
        if (in.scale[0] <= 0 || !in.scale[1] || !std::isfinite(in.scale[0]) ||
            !std::isfinite(in.scale[1]))
            return 24;
        d.vs = program(in.vs, true);
        d.ps = program(in.ps, false);
        if (!d.vs || !d.ps)
            return !d.vs ? 25 : 26;
        d.pair = d.vs->key.substr(0, 12) + ":" + d.ps->key.substr(0, 12);
        d.meta = in;
        d.meta.vs = d.vs->key.c_str();
        d.meta.ps = d.ps->key.c_str();
        d.meta.context = nullptr;
        d.meta.push = nullptr;
        int rc = bind_program(*d.vs, in, d.material, 0);
        if (rc)
            return 2000 + rc;
        rc = bind_program(*d.ps, in, d.material, 1);
        if (rc)
            return 4000 + rc;
        d.vertices.resize(size_t(in.count) * 16);
        rc = in.vertices(in.context, d.vertices.data(), d.vs->attrs, in.count);
        if (rc)
            return 6000 + rc;
        d.bytes = align(in.count * 64, 512) + 4096;
        for (unsigned j = 0; j < 7; j++) {
            const auto& im = d.material.textures[j];
            if (!im.base)
                continue;
            if (im.base == in.target) {
                if (im.width != in.width || im.height != in.height || im.pitch != in.pitch ||
                    im.format != in.format || im.offset[0] || im.mip_count != 1)
                    return 28;
                d.linked = true;
            }
            auto bytes = span(im);
            if (!bytes || bytes > 24u * 1024 * 1024)
                return 29;
            d.bytes += bytes;
        }
        return 0;
    }
};
} // namespace wsm
