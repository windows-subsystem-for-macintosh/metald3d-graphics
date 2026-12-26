// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "guest.hpp"
#include <cmath>
namespace wsm {
struct Clip {
    unsigned l, t, r, b;
};
inline Clip clip_of(const Draw& d) {
    const auto& m = d.meta;
    Clip fallback{m.left, m.top, m.right, m.bottom};
    if (!d.vs || d.vs->transform.empty() || d.vertices.size() != size_t(m.count) * 16 ||
        d.material.previous || d.linked || m.count == 0)
        return fallback;
    double lo[] = {1e10, 1e10}, hi[] = {-1e10, -1e10};
    for (unsigned n = 0; n < m.count; n++) {
        double sum[4] = {}, mag[4] = {};
        for (const Words& inst : d.vs->transform) {
            float v = inst[2] == 16 ? 1.f : d.vertices[n * 16 + inst[2]], c = 1.f;
            if (inst[3] != 512)
                memcpy(&c, d.material.constants[0] + inst[3], 4);
            if (!std::isfinite(v) || !std::isfinite(c) || std::abs(v) > 1e12f || std::abs(c) > 1e12f)
                return fallback;
            double term = double(v) * c;
            sum[inst[1]] += term;
            mag[inst[1]] += std::abs(term);
        }
        const double dw = mag[3] * 1e-5 + 1e-9;
        if (sum[3] <= dw || sum[3] < 1e-4)
            return fallback;
        // Positive homogeneous w on all vertices puts projected extrema at
        // vertices. Include a cancellation-sensitive guard band and two pixels.
        for (unsigned j = 0; j < 2; j++) {
            const double q = sum[j] / sum[3];
            double center = m.translate[j] + double(m.scale[j]) * q;
            double margin = 2 + std::abs(double(m.scale[j])) *
                                    ((mag[j] * 1e-5 + 1e-9 + std::abs(q) * dw) / (sum[3] - dw));
            if (!(std::abs(center) + margin < 1e7))
                return fallback;
            lo[j] = std::min(lo[j], center - margin);
            hi[j] = std::max(hi[j], center + margin);
        }
    }
    const auto lower = [](double x) { return unsigned(std::floor(std::max(0.0, x))); };
    const auto upper = [](double x) { return unsigned(std::ceil(std::max(0.0, x))); };
    Clip r{std::max(m.left, lower(lo[0])), std::max(m.top, lower(lo[1])), std::min(m.right, upper(hi[0])),
           std::min(m.bottom, upper(hi[1]))};
    if (r.l >= r.r || r.t >= r.b)
        return fallback;
    return r;
}
} // namespace wsm
