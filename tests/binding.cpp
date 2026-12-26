// SPDX-License-Identifier: GPL-3.0-or-later
#include "../runtime/wsm/adaptive.hpp"
#include <cassert>
#include <cstdio>
#include <limits>
int main(int argc, char** argv) {
    assert(argc == 2);
    using namespace wsm;
    std::string key(64, 'b');
    Program p(argv[1], key, false);
    assert(p.valid);
    Program wrong(argv[1], key, true);
    assert(!wrong.valid);
    Program missing(argv[1], "../invalid", true);
    assert(!missing.valid);
    md_input in{};
    unsigned char push[32]{};
    const uint64_t start = 0x100001000ULL;
    memcpy(push + 16, &start, 8);
    in.push = push;
    in.push_size = 24;
    uint32_t values[] = {15, 32, 159, 224};
    in.context = values;
    in.read = [](void* ctx, uint64_t loc, void* dest, uint32_t size) {
        if (size != 4 || loc < 0x100001000ULL || loc > 0x10000100cULL)
            return 0;
        memcpy(dest, (const uint8_t*)ctx + (loc - 0x100001000ULL), size);
        return 1;
    };
    Material m;
    assert(bind_program(p, in, m, 1) == 0);
    assert(memcmp(values, m.constants[1] + 4, sizeof values) == 0);
    in.push_size = 20;
    assert(bind_program(p, in, m, 1) == 12);
    in.push_size = 24;
    uint64_t bogus = std::numeric_limits<uint64_t>::max() - 3;
    memcpy(push + 16, &bogus, 8);
    assert(bind_program(p, in, m, 1) == 14);
    memcpy(push + 16, &start, 8);
    p.code = {{5, 1, 1, 0}};
    assert(bind_program(p, in, m, 1) == 11);
    p.code = {{0, 1, 0, 0}, {17, 0, 512, 0}};
    assert(bind_program(p, in, m, 1) == 15);
    p.code = {{0, 0, 0, 0}, {(1u << 16) | 18, 0, 0, 0}};
    in.texture = [](void*, uint64_t, uint64_t, int, md_image*) { return 12; };
    assert(bind_program(p, in, m, 1) == 0); // non-taken branch must not request a descriptor
    p.code[0][1] = 1;
    assert(bind_program(p, in, m, 1) == 112);
    Trial t;
    for (unsigned i = 0; i < 3; i++)
        t.check(0, 25, 4);
    assert(t.shadow() && !t.qualified);
    t.check(2, 25, 4);
    assert(t.qualified);
    t.draws = 255;
    assert(t.shadow());
    t.check(4, 25, 4);
    assert(!t.qualified && t.blocked);
    Trial idle;
    for (int i = 0; i < 8; i++)
        idle.check(0, 0, 4);
    assert(idle.blocked && !idle.qualified);
    md_image image{};
    image.base = push;
    image.width = image.height = 1;
    image.format = 87;
    image.mip_count = 1;
    image.stride[0] = 4;
    assert(span(image) == 512);
    image.mip_count = 18;
    assert(!span(image));
    std::puts("binder: bounds, lazy descriptors, activation, rejection PASS");
}
