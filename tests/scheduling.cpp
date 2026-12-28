// SPDX-License-Identifier: GPL-3.0-or-later
#include "../runtime/wsm/scheduling.hpp"
#include "../runtime/wsm/memo.hpp"
#include "../runtime/wsm/transfer.hpp"
#include <cassert>
#include <array>
#include <cstdio>
using namespace wsm;
static Draw pass(uint8_t* base) {
    Draw d;
    d.meta.target = base;
    d.meta.width = d.meta.height = 8;
    d.meta.pitch = 32;
    d.meta.format = 87;
    d.bytes = 4608;
    return d;
}
int main() {
    std::array<uint8_t, 8192> space{};
    Draw a = pass(space.data()), b = pass(space.data() + 256);
    Draw c = pass(space.data() + 500);
    assert(!same(a.meta, b.meta));
    assert(!storage(a.meta).intersects(storage(b.meta)));
    assert(storage(b.meta).intersects(storage(c.meta)));
    assert(!storage(a.meta).intersects(storage(c.meta)));
    assert(storage(a.meta).intersects({nullptr, 0}));
    assert(storage(a.meta).intersects({reinterpret_cast<void*>(UINTPTR_MAX - 1), 4}));
    Schedule plan;
    assert(plan.fits(a, true, 8192, 4096));
    assert(!plan.fits(a, true, 6655, 4096));
    assert(!plan.fits(a, true, 8192, 2047));
    auto& tex = a.material.textures[0];
    tex.base = space.data() + 512;
    tex.width = 8;
    tex.height = 8;
    tex.format = 87;
    tex.mip_count = 2;
    tex.offset[0] = 0;
    tex.offset[1] = 768;
    tex.stride[0] = 32;
    tex.stride[1] = 16;
    plan.add(a, true);
    assert(plan.reads.size() == 2 && plan.writes.size() == 1);
    assert(!plan.dependent(b, true));
    assert(plan.dependent(c, true)); // output would overwrite a sampled texture
    assert(!plan.hazard({space.data() + 1290, 3}, false));
    assert(plan.hazard({space.data() + 1290, 3}, true));
    assert(plan.hazard({space.data() + 255, 2}, false));
    assert(!plan.hazard({space.data() + 256, 1}, true));
    b.material.textures[0] = tex;
    b.material.textures[0].base = space.data() + 1;
    assert(plan.dependent(b, true)); // CPU texture source reads an earlier pending write
    plan.reset();
    assert(!plan.dependent(b, true));
    assert(!plan.outputBytes && !plan.inputBytes && plan.reads.empty() && plan.writes.empty());
    Draw d = pass(space.data() + 512);
    d.material.textures[0] = tex;
    d.material.textures[0].base = space.data();
    d.material.textures[0].mip_count = 1;
    plan.add(a, true);
    plan.resident = true;
    assert(plan.dependent(d, true)); // overlaps an earlier input
    d.meta.target = space.data() + 2048;
    assert(!plan.dependent(d, true)); // complete first-level match
    d.material.textures[0].format = 28;
    assert(plan.dependent(d, true));
    d.material.textures[0].format = 87;
    d.material.textures[0].stride[0] = 64;
    assert(plan.dependent(d, true));
    plan.reset();

    Program vs("not-present", std::string(64, 'a'), true);
    Program ps("not-present", std::string(64, 'b'), false);
    vs.extent = ps.extent = 2;
    vs.transform = {{30, 0, 0, 512}, {30, 1, 1, 512}, {30, 2, 2, 512}, {30, 3, 3, 512}};
    auto task = pass(space.data());
    task.vs = &vs;
    task.ps = &ps;
    auto& m = task.meta;
    m.right = m.width = 1280;
    m.bottom = m.height = 800;
    m.scale[0] = m.translate[0] = 640;
    m.scale[1] = -400;
    m.translate[1] = 400;
    m.count = 3;
    task.vertices.resize(48);
    for (unsigned i = 0; i < 3; i++)
        task.vertices[i * 16 + 3] = 1;
    task.vertices[16] = .25f;
    task.vertices[33] = -.5f;
    auto clip = clip_of(task);
    assert(clip.l <= 640 && clip.t <= 400 && clip.r >= 800 && clip.b >= 600);
    assert(clip.l > 630 && clip.r < 810);
    task.vertices[3] = -1;
    assert(clip_of(task).l == 0 && clip_of(task).r == 1280);
    task.vertices[3] = 1.0f;
    task.vertices[16] = std::numeric_limits<float>::quiet_NaN();
    assert(clip_of(task).r == 1280);
    task.vertices[16] = .25f;

    LayerCache cache;
    auto item = pass(space.data());
    item.vs = &vs;
    item.ps = &ps;
    item.meta.count = 3;
    item.vertices.resize(48);
    item.material.textures[0] = tex;
    std::vector<Draw> one{item};
    assert(!cache.reuse(one) && cache.pending);
    memset(space.data(), 127, 256);
    cache.remember(item.meta);
    memset(space.data(), 0, 256);
    assert(cache.reuse(one) && space[5] == 127);
    memset(space.data(), 0, 256);
    one[0].material.constants[1][4] = 19;
    assert(!cache.reuse(one));
    one[0].material.constants[1][4] = 0;
    space[1281] = 1;
    assert(!cache.reuse(one)); // a single byte at mip 1 is different
    space[1281] = 0;
    assert(cache.reuse(one));
    assert(!cache.reuse(one)); // different Load input this time
    std::puts("PASS overlap, adjacency, old-input/new-output, mip aliases, capacities, reset");
}
