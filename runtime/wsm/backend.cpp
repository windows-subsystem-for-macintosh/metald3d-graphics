// SPDX-License-Identifier: GPL-3.0-or-later
// One device and private queue per WSM execution thread. Shadow validation
// never changes application memory. Active mode skips the software draw only
// after successful admission. A post-submit error is fatal, never a rerun.
#include "gpu.hpp"
#include "adaptive.hpp"
#include "memo.hpp"
#include <fcntl.h>
#include <sstream>
#include <unordered_set>

namespace {
using namespace wsm;
using Clock = std::chrono::steady_clock;
double elapsed(Clock::time_point a) {
    return std::chrono::duration<double, std::milli>(Clock::now() - a).count();
}
struct Run {
    unsigned rev, samples = 0, minPixels = 0, maxBatch = 0;
    std::string mode;
    struct Rule {
        unsigned count = 0, area = 0;
    };
    std::unordered_map<std::string, Rule> allowed;
    Learner learner;
    Trial* trial = nullptr;
    bool comparing = false;
    unsigned promotions = 0, dynamicTaken = 0, rejected = 0;
    std::map<std::string, unsigned> hardware;
    std::unordered_map<std::string, unsigned> visits;
    std::map<int, unsigned> misses;
    unsigned total = 0, accepted = 0, submitted = 0, comparisons = 0, batches = 0, errors = 0,
             reported = 0;
    uint64_t vertices = 0, uploads = 0, readback = 0;
    double time = 0, sync = 0;
    Schedule scheduler;
    LayerCache memo;
    unsigned cached = 0, cacheBatches = 0;
    bool memoize = false;
    bool multiple = false;
    unsigned segments = 0;
    std::string path;
    Programs programs;
    std::unique_ptr<GPU> driver;
    std::vector<Draw> batch;
    std::vector<uint8_t> before;
    Clock::time_point cpuStart;
    double lastGpu = 0, lastWall = 0;
    unsigned logMark = 0;
    explicit Run(unsigned n)
        : rev(n), path("/opt/wsm/md/r" + std::to_string(n)), programs(path + "/shaders") {
        std::ifstream f(path + "/mode.txt");
        if (!(f >> mode >> samples >> minPixels >> maxBatch) ||
            (mode != "audit" && mode != "verify" && mode != "active" && mode != "adaptive") ||
            !maxBatch || maxBatch > batchLimit || (mode == "verify" && !samples))
            throw std::runtime_error("invalid control");
        std::string k;
        while (f >> k) {
            if (k == "memo") {
                memoize = true;
                continue;
            }
            if (k == "segments") {
                multiple = true;
                continue;
            }
            if (k == "resident") {
                multiple = true;
                scheduler.resident = true;
                continue;
            }
            auto delim = k.find('/');
            auto start = k.substr(0, delim);
            if (start.size() != 25 || start[12] != ':' ||
                start.find_first_not_of("0123456789abcdef:") != std::string::npos)
                throw std::runtime_error("invalid admission key");
            Rule rule{};
            if (delim != std::string::npos) {
                std::string dims = k.substr(delim + 1);
                std::replace(dims.begin(), dims.end(), '/', ' ');
                std::istringstream limits(dims);
                if (!(limits >> rule.count >> rule.area) || rule.count > 8192 || rule.area > 4096 * 4096)
                    throw std::runtime_error("invalid admission limits");
            }
            allowed[start] = rule;
        }
        if (mode == "adaptive" && (samples < 3 || samples > 16))
            throw std::runtime_error("bad learning sample count");
        if (mode == "active" && allowed.empty())
            throw std::runtime_error("no qualified programs");
        driver = std::make_unique<GPU>(programs.dir);
        fprintf(stderr, "md3d init=%u mode=%s min=%u samples=%u batch=%u pairs=%zu\n", n, mode.c_str(),
                minPixels, samples, maxBatch, allowed.size());
    }
    Clock::time_point reportTime{};
    void report(bool force = false) {
        if (reported == total && !force)
            return;
        const auto now = Clock::now();
        if (!force && logMark && total - logMark < 350 &&
            std::chrono::duration_cast<std::chrono::milliseconds>(now - reportTime).count() < 440 &&
            !errors)
            return;
        reportTime = now;
        logMark = total;
        reported = total;
        const auto& d = driver->device;
        std::string causes;
        for (auto [k, n] : misses)
            causes += " " + std::to_string(k) + ":" + std::to_string(n);
        fprintf(
            stderr,
            "md3d stat rev=%u mode=%s draws=%u admitted=%u taken=%u verified=%u batches=%u surfaces=%u "
            "verts=%llu "
            "submits=%llu ticks=%llu hz=%llu gpu=%.4f wall=%.4f wait=%.4f up=%llu down=%llu reused=%llu "
            "refresh=%llu links=%llu trimmed=%llu cached=%u cache_batches=%u promotions=%u auto_draws=%u "
            "rejected=%u errors=%u fallback%s\n",
            rev, mode.c_str(), total, accepted, submitted, comparisons, batches, segments,
            (unsigned long long)vertices, (unsigned long long)d.serial, (unsigned long long)d.totalTicks,
            (unsigned long long)d.frequency, 1000. * d.totalTicks / d.frequency, time, sync,
            (unsigned long long)uploads, (unsigned long long)readback, (unsigned long long)driver->reused,
            (unsigned long long)driver->refresh, (unsigned long long)driver->links,
            (unsigned long long)driver->trimmed, cached, cacheBatches, promotions, dynamicTaken, rejected,
            errors, causes.c_str());
        std::string path = "/tmp/wsm15panel/metal-state.json";
        auto temp = path + "." + std::to_string(getpid()) + ".part";
        int fd = open(temp.c_str(), O_WRONLY | O_NOFOLLOW | O_CLOEXEC | O_CREAT | O_EXCL, 0600);
        if (fd >= 0) {
            char buf[720];
            int len = snprintf(
                buf, sizeof buf,
                R"({"mode":"%s","revision":%u,"opportunities":%u,"taken":%u,"software":%u,"memo":%u,"checks":%u,"learned":%u,"dynamic":%u,"submits":%llu,"ticks":%llu,"frequency":%llu,"errors":%u})",
                mode.c_str(), rev, total, submitted, total - submitted - cached, cached, comparisons,
                promotions, dynamicTaken, (unsigned long long)d.serial, (unsigned long long)d.totalTicks,
                (unsigned long long)d.frequency, errors);
            const bool ok = len > 0 && len < int(sizeof buf) && write(fd, buf, size_t(len)) == len;
            close(fd);
            if (!ok || rename(temp.c_str(), path.c_str()) != 0)
                unlink(temp.c_str());
        }
    }
    void inspect_results() {
        // MD_AFTER has already completed the real CPU draws on this thread.
        size_t at = 0;
        for (auto& out : driver->returns) {
            const auto& d = batch.at(at);
            const auto& s = d.meta;
            size_t first = at;
            while (at < batch.size() && same(s, batch[at].meta))
                ++at;
            if (d.prior.empty())
                throw std::runtime_error("missing check input");
            size_t delta = out.dst - s.target;
            unsigned left = unsigned(delta % s.pitch), top = unsigned(delta / s.pitch);
            if (left + out.width > 4 * s.width || top + out.height > s.height)
                throw std::runtime_error("comparison bounds");
            uint64_t sum = 0, changed = 0, high = 0, affected = 0, maxDelta = 0;
            for (unsigned y = 0; y < s.height; y++) {
                const auto* cpu = s.target + size_t(y) * s.pitch;
                const auto* prior = d.prior.data() + size_t(y) * 4 * s.width;
                bool in = y >= top && y < top + out.height;
                for (unsigned x = 0; x < s.width * 4; x += 4) {
                    const uint8_t* gpu = (in && x >= left && x < left + out.width)
                                             ? driver->readback.base + out.offset +
                                                   size_t(y - top) * out.rowPitch + (x - left)
                                             : prior + x;
                    unsigned worst = 0;
                    for (unsigned k = 0; k < 4; k++) {
                        unsigned v = unsigned(std::abs(int(cpu[x + k]) - int(gpu[k])));
                        sum += v;
                        worst = std::max(worst, v);
                    }
                    maxDelta = std::max(maxDelta, uint64_t(worst));
                    changed += worst > 0;
                    high += worst > 8;
                    affected += memcmp(prior + x, cpu + x, 4) != 0;
                }
            }
            ++comparisons;
            if (comparisons < 450 || (high > 0 && maxDelta > 16))
                fprintf(stderr,
                        "md3d audit rev=%u submission=%u segments=%zu id=%s size=%ux%u draws=%zu "
                        "affected=%llu diff=%llu gt8=%llu max=%llu mae=%.7f\n",
                        rev, batches, driver->returns.size(), d.pair.c_str(), s.width, s.height,
                        at - first, (unsigned long long)affected, (unsigned long long)changed,
                        (unsigned long long)high, (unsigned long long)maxDelta,
                        sum / (4. * s.width * s.height));
        }
        if (at != batch.size())
            throw std::runtime_error("omitted segment");
    }
    void submit() {
        if (batch.empty())
            return;
        auto begin = Clock::now();
        const auto& i = batch.front().meta;
        bool memoAllowed = memoize && (mode == "active" || mode == "adaptive") && !comparing;
        // A learned program has a periodic requalification schedule. Keep it
        // on that path rather than looking up an identical layer.
        if (memoAllowed)
            for (const auto& d : batch)
                if (d.dynamic) {
                    memoAllowed = false;
                    break;
                }
        if (memoAllowed && memo.reuse(batch)) {
            cached += batch.size();
            cacheBatches++;
            batch.clear();
            scheduler.reset();
            time += elapsed(begin);
            return;
        }
        auto startTick = driver->device.totalTicks;
        driver->render(batch);
        lastGpu = (driver->device.totalTicks - startTick) * 1000. / driver->device.frequency;
        ++batches;
        segments += unsigned(driver->returns.size());
        for (const auto& d : batch) {
            vertices += d.meta.count;
        }
        uploads += driver->offset;
        readback += driver->totalRead;
        if (mode == "audit") {
            inspect_results();
            batch.clear();
            scheduler.reset();
        } else if (!comparing) {
            driver->write();
            if (memoAllowed)
                memo.remember(i);
            if (batches <= 15)
                fprintf(stderr,
                        "md3d batch rev=%u id=%s draws=%zu target=%ux%u clip=%u,%u,%u,%u load=%u up=%zu "
                        "down=%zu ticks=%llu wall=%.4f\n",
                        rev, batch[0].pair.c_str(), batch.size(), i.width, i.height, driver->left,
                        driver->top, driver->right, driver->bottom, i.load_op, driver->offset,
                        driver->totalRead, (unsigned long long)(driver->device.totalTicks - startTick),
                        elapsed(begin));
            for (const auto& d : batch) {
                hardware[d.pair]++;
                if (d.dynamic)
                    ++dynamicTaken;
            }
            submitted += batch.size();
            batch.clear();
            scheduler.reset();
        }
        lastWall = elapsed(begin);
        time += lastWall;
    }
    void compare() {
        if (batch.size() != 1 || !comparing)
            throw std::runtime_error("unexpected comparison");
        double cpuMillis = elapsed(cpuStart);
        const auto& d = batch.front();
        const auto& m = d.meta;
        uint64_t sum = 0;
        unsigned different = 0, over2 = 0, over8 = 0, worst = 0, gpuChanged = 0, cpuChanged = 0;
        for (unsigned y = 0; y < m.height; y++) {
            const auto* cpu = m.target + size_t(y) * m.pitch;
            const auto* gpuRow = (y < driver->top || y >= driver->bottom) ? nullptr : driver->result(y);
            const auto* prior = before.data() + size_t(y) * m.width * 4;
            for (unsigned x = 0; x < m.width * 4; x += 4) {
                const auto* gpu = (!gpuRow || x < 4 * driver->left || x >= 4 * driver->right)
                                      ? prior + x
                                      : gpuRow + x - 4 * driver->left;
                gpuChanged += memcmp(prior + x, gpu, 4) != 0;
                cpuChanged += memcmp(prior + x, cpu + x, 4) != 0;
                unsigned e = 0;
                for (unsigned k = 0; k < 4; k++) {
                    unsigned v = unsigned(std::abs(int(cpu[x + k]) - int(gpu[k])));
                    sum += v;
                    e = std::max(e, v);
                }
                worst = std::max(worst, e);
                different += e != 0;
                over2 += e > 2;
                over8 += e > 8;
            }
        }
        ++comparisons;
        auto& im = d.material.textures[0];
        unsigned aniso = 0;
        for (auto& image : d.material.textures)
            aniso = std::max(aniso, image.anisotropy);
        fprintf(stderr,
                "md3d cmp rev=%u id=%s size=%ux%u clip=%u,%u,%u,%u n=%u tex=%ux%u:%u mips=%u aniso=%u "
                "prev=%d blend=%u first=%u load=%u changed=%u,%u diff=%u gt2=%u gt8=%u max=%u mae=%.7f "
                "gpu=%.4f device=%.4f software=%.4f\n",
                rev, d.pair.c_str(), m.width, m.height, m.left, m.top, m.right, m.bottom, m.count,
                im.width, im.height, im.format, im.mip_count, aniso, int(d.material.previous || d.linked),
                m.blend.enabled, m.attachment_first, m.load_op, gpuChanged, cpuChanged, different, over2,
                over8, worst, double(sum) / (4. * m.width * m.height), lastGpu, lastWall, cpuMillis);
        if (trial) {
            bool was = trial->qualified;
            trial->check(worst, cpuChanged, samples);
            if (trial->blocked) {
                ++rejected;
                fprintf(stderr, "md3d demote rev=%u id=%s worst=%u\n", rev, d.pair.c_str(), worst);
            } else if (!was && trial->qualified) {
                ++promotions;
                fprintf(stderr, "md3d promote rev=%u id=%s compared=%u nonempty=%u\n", rev,
                        d.pair.c_str(), trial->checked, trial->meaningful);
            }
        }
        comparing = false;
        trial = nullptr;
        batch.clear();
        scheduler.reset();
    }
    int fallback(int rc) {
        ++misses[rc];
        if (!batch.empty())
            submit();
        return MD_FALLBACK;
    }
    int draw(const md_input& m) {
        ++total;
        if (mode == "audit" && samples && comparisons >= samples)
            return fallback(49);
        if (m.reject)
            return fallback(int(m.reject));
        if (uint64_t(m.width) * m.height < minPixels)
            return fallback(40);
        const std::string pair = std::string(m.vs).substr(0, 12) + ":" + std::string(m.ps).substr(0, 12);
        bool shadow = mode == "verify";
        Trial* candidate = nullptr;
        const auto it = allowed.find(pair);
        if (it == allowed.end()) {
            if (mode == "adaptive") {
                candidate = learner.lookup(path, m, rev);
                if (!candidate)
                    return fallback(41);
                shadow = candidate->shadow();
            } else if (!allowed.empty())
                return fallback(41);
        } else {
            const auto& rule = it->second;
            if ((m.count < rule.count || (m.right - m.left) * (m.bottom - m.top) < rule.area) &&
                (batch.empty() || !same(m, batch.back().meta)))
                return fallback(44);
        }
        if (shadow && !batch.empty())
            submit();
        const std::string shape =
            mode == "verify" ? pair + ":" + std::to_string(m.count) + ":" + std::to_string(m.width > 900)
                             : pair;
        if (mode == "verify" && visits[shape] >= samples)
            return fallback(42);
        if (!batch.empty() && (batch.size() >= maxBatch || (!same(m, batch.back().meta) && !multiple)))
            submit();
        if (batch.empty() || (multiple && (!same(m, batch.back().meta) || m.attachment_first))) {
            const auto now = Clock::now();
            m.sync(m.context);
            sync += elapsed(now);
        }
        Draw d;
        int rc = programs.prepare(d, m);
        if (rc)
            return fallback(rc);
        rc = validate_draw(d);
        if (rc)
            return fallback(rc);
        if ((candidate || !shadow) && (d.material.previous || d.linked))
            return fallback(43);
        bool another = batch.empty() || !same(m, batch.back().meta);
        if (!batch.empty() &&
            (scheduler.dependent(d, another) || !scheduler.fits(d, another, uploadCap, readCap) ||
             (m.attachment_first && m.load_op == 1 && !another))) {
            submit();
            another = true;
        }
        if (!scheduler.fits(d, another, uploadCap, readCap))
            return fallback(46);
        try {
            driver->pipeline(d);
        } catch (const std::exception& err) {
            if (candidate)
                candidate->blocked = true;
            if (!misses[45])
                fprintf(stderr, "md3d declined=%s reason=%s\n", pair.c_str(), err.what());
            return fallback(45);
        }
        if (mode == "audit" && another) {
            d.prior.resize(size_t(m.width) * m.height * 4);
            for (unsigned y = 0; y < m.height; y++)
                memcpy(d.prior.data() + size_t(y) * m.width * 4, m.target + size_t(y) * m.pitch,
                       m.width * 4);
        }
        ++accepted;
        if (candidate)
            ++candidate->draws;
        if (shadow) {
            trial = candidate;
            comparing = true;
            ++visits[shape];
            before.resize(size_t(m.width) * m.height * 4);
            for (unsigned y = 0; y < m.height; y++)
                memcpy(before.data() + size_t(y) * m.width * 4, m.target + size_t(y) * m.pitch,
                       m.width * 4);
        }
        if (!shadow && candidate)
            d.dynamic = true;
        if (mode != "audit" && !shadow && !hardware.count(pair) && !visits["hardware-" + pair]++)
            fprintf(stderr, "md3d select rev=%u id=%s size=%ux%u tex=%ux%u vertices=%u\n", rev,
                    pair.c_str(), m.width, m.height, d.material.textures[0].width,
                    d.material.textures[0].height, m.count);
        scheduler.add(d, another);
        batch.push_back(std::move(d));
        if (shadow) {
            submit();
            cpuStart = Clock::now();
            return MD_COMPARE;
        }
        if (mode == "audit")
            return MD_COMPARE;
        if (maxBatch == 1)
            submit();
        return MD_TAKEN;
    }
};
Run* run = nullptr;
bool failed = false;
} // namespace
extern "C" int metald3d_step(md_event event, const md_input* m) {
    try {
        if (event == MD_DESTROY) {
            if (run) {
                run->report(true);
                delete run;
                run = nullptr;
            }
            failed = false;
            return 0;
        }
        if (failed)
            return MD_FALLBACK;
        if (event == MD_BEGIN) {
            if (!m || m->abi != MD_ABI || m->size != sizeof(*m))
                throw std::runtime_error("invalid ABI");
            if (!run)
                run = new Run(m->revision);
            return run->multiple ? MD_SEGMENTED : MD_TAKEN;
        }
        if (!run)
            return MD_FALLBACK;
        if (event == MD_READ_GUARD || event == MD_CLEAR_GUARD)
            return run->scheduler.hazard(ByteRange(m->target, m->width), event == MD_CLEAR_GUARD);
        if (event == MD_DRAW)
            return run->draw(*m);
        if (event == MD_AFTER && run->mode != "audit")
            run->compare();
        if (event == MD_FLUSH || event == MD_END)
            run->submit();
        if (event == MD_END)
            run->report();
        return MD_FALLBACK;
    } catch (const std::exception& ex) {
        fprintf(stderr, "md3d fault=%s event=%d\n", ex.what(), int(event));
    } catch (...) {
        fprintf(stderr, "md3d fault=unknown event=%d\n", int(event));
    }
    failed = true;
    if (run) {
        ++run->errors;
        if (run->driver->submitted || (!run->comparing && !run->batch.empty()))
            return MD_ABORT;
    }
    return MD_FALLBACK;
}
