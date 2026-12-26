// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "guest.hpp"
#include <chrono>
#include <cstdio>
#include <fstream>
#include <unordered_map>
#include <unistd.h>

namespace wsm {
struct Trial {
    unsigned checked = 0, meaningful = 0, draws = 0;
    bool qualified = false, blocked = false;
    void check(unsigned maxDiff, unsigned changed, unsigned repeats) {
        // No new pipeline becomes active on a no-op alone. Recheck a sample
        // periodically and immediately demote it on a reference disagreement.
        if (maxDiff > 2) {
            blocked = true;
            qualified = false;
            return;
        }
        ++checked;
        if (changed)
            ++meaningful;
        if (checked >= repeats && meaningful >= 2)
            qualified = true;
        if (!meaningful && checked >= 8)
            blocked = true;
    }
    bool shadow() const {
        return !qualified || draws % 256 == 255;
    }
};
struct Ticket {
    std::string vs, ps;
    bool ready = false, blocked = false;
    uint32_t count = 0;
    std::map<std::array<uint32_t, 11>, Trial> trials;
    Trial* shape(const md_input& m) {
        std::array<uint32_t, 11> key = {m.format,     m.primitive,     m.attributes, m.indexed,
                                        m.cull,       m.blend.enabled, m.blend.src,  m.blend.dst,
                                        m.blend.asrc, m.blend.adst,    m.blend.mask};
        if (trials.size() >= 12 && trials.find(key) == trials.end())
            return nullptr;
        auto& t = trials[key];
        return t.blocked ? nullptr : &t;
    }
};
inline bool readable(const std::string& name) {
    return access(name.c_str(), R_OK) == 0;
}
struct Learner {
    std::unordered_map<std::string, Ticket> tickets;
    static bool validKey(const char* str) {
        return str && std::strlen(str) == 64 && strspn(str, "0123456789abcdef") == 64;
    }
    Trial* lookup(const std::string& root, const md_input& m, unsigned rev) {
        if (m.width < 64 || m.height < 64 || !validKey(m.vs) || !validKey(m.ps))
            return nullptr;
        const auto key = std::string(m.vs) + "-" + m.ps;
        if (tickets.find(key) == tickets.end()) {
            if (tickets.size() >= 96)
                return nullptr;
            auto& entry = tickets[key];
            entry.vs = m.vs;
            entry.ps = m.ps;
            if (readable(root + "/shaders/" + entry.vs + ".bind") &&
                readable(root + "/shaders/" + entry.ps + ".bind") &&
                !readable(root + "/ready/" + key + ".ok")) {
                // Existing but unqualified catalog items are not dynamic candidates.
                entry.blocked = true;
                return nullptr;
            }
            fprintf(stderr, "md3d want rev=%u vs=%s ps=%s\n", rev, m.vs, m.ps);
        }
        auto& entry = tickets.at(key);
        if (entry.blocked)
            return nullptr;
        if (!entry.ready) {
            if ((entry.count++ % 4) != 0)
                return nullptr;
            entry.ready = readable(root + "/ready/" + key + ".ok");
            if (!entry.ready) {
                entry.blocked = readable(root + "/ready/" + key + ".no");
                return nullptr;
            }
        }
        return entry.shape(m);
    }
};
} // namespace wsm
