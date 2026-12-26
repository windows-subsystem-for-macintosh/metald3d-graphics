// SPDX-License-Identifier: GPL-3.0-or-later
// One device and private queue per WSM execution thread. Shadow validation
// never changes application memory. Active mode skips the software draw only
// after successful admission. A post-submit error is fatal, never a rerun.
#include "gpu.hpp"
#include "adaptive.hpp"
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
    uint64_t vertices = 0, covered = 0, uploads = 0, readback = 0;
    double time = 0, sync = 0;
    bool disabled = false;
    size_t planned = 0;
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
            (mode != "verify" && mode != "active" && mode != "adaptive") || !maxBatch ||
            maxBatch > batchLimit || (mode == "verify" && !samples))
            throw std::runtime_error("invalid control");
        std::string k;
        while (f >> k) {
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
            "md3d stat rev=%u mode=%s draws=%u admitted=%u taken=%u verified=%u batches=%u verts=%llu "
            "submits=%llu ticks=%llu hz=%llu gpu=%.4f wall=%.4f wait=%.4f up=%llu down=%llu reused=%llu "
            "refresh=%llu promotions=%u auto_draws=%u rejected=%u errors=%u fallback%s\n",
            rev, mode.c_str(), total, accepted, submitted, comparisons, batches,
            (unsigned long long)vertices, (unsigned long long)d.serial, (unsigned long long)d.totalTicks,
            (unsigned long long)d.frequency, 1000. * d.totalTicks / d.frequency, time, sync,
            (unsigned long long)uploads, (unsigned long long)readback, (unsigned long long)driver->reused,
            (unsigned long long)driver->refresh, promotions, dynamicTaken, rejected, errors,
            causes.c_str());
        std::string path = "/tmp/wsm15panel/metal-state.json";
        auto temp = path + "." + std::to_string(getpid()) + ".part";
        int fd = open(temp.c_str(), O_WRONLY | O_NOFOLLOW | O_CLOEXEC | O_CREAT | O_EXCL, 0600);
        if (fd >= 0) {
            char buf[720];
            int len = snprintf(
                buf, sizeof buf,
                R"({"mode":"%s","revision":%u,"opportunities":%u,"taken":%u,"software":%u,"checks":%u,"learned":%u,"dynamic":%u,"submits":%llu,"ticks":%llu,"frequency":%llu,"errors":%u})",
                mode.c_str(), rev, total, submitted, total - submitted, comparisons, promotions,
                dynamicTaken, (unsigned long long)d.serial, (unsigned long long)d.totalTicks,
                (unsigned long long)d.frequency, errors);
            const bool ok = len > 0 && len < int(sizeof buf) && write(fd, buf, size_t(len)) == len;
            close(fd);
            if (!ok || rename(temp.c_str(), path.c_str()) != 0)
                unlink(temp.c_str());
        }
    }
    void submit() {
        if (batch.empty())
            return;
        auto begin = Clock::now();
        const auto& i = batch.front().meta;
        auto startTick = driver->device.totalTicks;
        driver->render(batch);
        lastGpu = (driver->device.totalTicks - startTick) * 1000. / driver->device.frequency;
        ++batches;
        for (const auto& d : batch) {
            vertices += d.meta.count;
        }
        uploads += driver->offset;
        readback += driver->transferred();
        if (!comparing) {
            driver->write(i);
            if (batches <= 15)
                fprintf(stderr,
                        "md3d batch rev=%u id=%s draws=%zu target=%ux%u clip=%u,%u,%u,%u load=%u up=%zu "
                        "down=%zu ticks=%llu wall=%.4f\n",
                        rev, batch[0].pair.c_str(), batch.size(), i.width, i.height, driver->left,
                        driver->top, driver->right, driver->bottom, i.load_op, driver->offset,
                        driver->transferred(),
                        (unsigned long long)(driver->device.totalTicks - startTick), elapsed(begin));
            for (const auto& d : batch)
                hardware[d.pair]++;
            submitted += batch.size();
            batch.clear();
            planned = 0;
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
        planned = 0;
    }
    int fallback(int rc) {
        ++misses[rc];
        if (!batch.empty())
            submit();
        return MD_FALLBACK;
    }
    int draw(const md_input& m) {
        ++total;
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
                (batch.empty() || batch.front().meta.target != m.target))
                return fallback(44);
        }
        if (shadow && !batch.empty())
            submit();
        const std::string shape =
            mode == "verify" ? pair + ":" + std::to_string(m.count) + ":" + std::to_string(m.width > 900)
                             : pair;
        if (mode == "verify" && visits[shape] >= samples)
            return fallback(42);
        if (!batch.empty() &&
            (batch.front().meta.target != m.target || batch.front().meta.width != m.width ||
             batch.front().meta.height != m.height || batch.size() >= maxBatch))
            submit();
        if (batch.empty()) {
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
        if (planned + d.bytes + size_t(align(m.width * 4, 256)) * m.height > uploadCap)
            submit();
        try {
            driver->pipeline(d);
        } catch (const std::exception& err) {
            if (candidate)
                candidate->blocked = true;
            if (!misses[45])
                fprintf(stderr, "md3d declined=%s reason=%s\n", pair.c_str(), err.what());
            return fallback(45);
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
            ++dynamicTaken;
        if (!shadow && !hardware.count(pair) && !visits["hardware-" + pair]++)
            fprintf(stderr, "md3d select rev=%u id=%s size=%ux%u tex=%ux%u vertices=%u\n", rev,
                    pair.c_str(), m.width, m.height, d.material.textures[0].width,
                    d.material.textures[0].height, m.count);
        planned += d.bytes;
        batch.push_back(std::move(d));
        if (shadow) {
            submit();
            cpuStart = Clock::now();
            return MD_COMPARE;
        }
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
            return MD_TAKEN;
        }
        if (!run)
            return MD_FALLBACK;
        if (event == MD_DRAW)
            return run->draw(*m);
        if (event == MD_AFTER)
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
