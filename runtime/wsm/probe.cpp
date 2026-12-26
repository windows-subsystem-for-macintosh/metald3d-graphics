// SPDX-License-Identifier: GPL-3.0-or-later
// Host callback contract check. Does not submit graphics; CPU remains authoritative.
#include "guest.hpp"
namespace {
using namespace wsm;
struct Test {
    Programs shaders;
    unsigned rows = 0, good = 0;
    std::map<int, unsigned> misses;
    std::map<std::string, unsigned> seen;
    explicit Test(unsigned revision) : shaders("/opt/wsm/md/r" + std::to_string(revision) + "/shaders") {}
    void next(const md_input& in) {
        ++rows;
        if (!in.reject)
            in.sync(in.context);
        Draw d;
        int rc = shaders.prepare(d, in);
        if (!rc)
            good++;
        else
            misses[rc]++;
        if (in.width >= 1000 || rows <= 16) {
            std::string pair = std::string(in.vs).substr(0, 10) + "." + std::string(in.ps).substr(0, 10);
            if (++seen[pair + ":" + std::to_string(rc)] <= 1) {
                const auto& im = d.material.textures[0];
                fprintf(stderr,
                        "md3d bind=%s rc=%d size=%ux%u fmt=%u v=%u f=%u n=%u im=%ux%u:%u s=%u,%u mips=%u "
                        "wrap=%u,%u prev=%d cull=%u ccw=%u\n",
                        pair.c_str(), rc, in.width, in.height, in.format, in.attributes, in.primitive,
                        in.count, im.width, im.height, im.format, im.min_filter, im.mag_filter,
                        im.mip_count, im.wrap_s, im.wrap_t, int(d.material.previous), in.cull, in.ccw);
            }
        }
    }
    void report() {
        std::string bad;
        for (auto [k, n] : misses)
            bad += " " + std::to_string(k) + ":" + std::to_string(n);
        fprintf(stderr, "md3d probe total=%u ready=%u misses%s\n", rows, good, bad.c_str());
    }
};
static Test* test;
} // namespace
extern "C" int metald3d_step(md_event op, const md_input* in) {
    try {
        if (op == MD_DESTROY) {
            delete test;
            test = nullptr;
            return 0;
        }
        if (op == MD_BEGIN) {
            if (in->size != sizeof(*in) || in->abi != MD_ABI)
                return 0;
            if (!test)
                test = new Test(in->revision);
            return test->rows < 3000 ? MD_TAKEN : MD_FALLBACK;
        }
        if (op == MD_DRAW)
            test->next(*in);
        if (op == MD_END && test->rows)
            test->report();
    } catch (...) {
        fprintf(stderr, "md3d probe_exception=1\n");
    }
    return MD_FALLBACK;
}
