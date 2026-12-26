// SPDX-License-Identifier: GPL-3.0-or-later
// The test workload is derived from iDroid tests/guest/metaltri.m, GPL-3.0-or-later.
// This replays the public test's command sequence, not proprietary system shaders.
#include "device.hpp"
#include "multipass.hpp"
#include <cmath>

using namespace md;
namespace {
constexpr unsigned N = 1024, side = 64;
constexpr auto format = DXGI_FORMAT_B8G8R8A8_UNORM;
using Pixel = std::array<uint8_t, 4>;
using Picture = std::array<Pixel, side * side>;
static_assert(sizeof(Picture) == side * side * 4);

void compute(Device& d, const std::string& dir) {
    Shader cs(dir, "triple_plus_one");
    D3D12_ROOT_PARAMETER p[2]{};
    p[0].ParameterType = D3D12_ROOT_PARAMETER_TYPE_SRV;
    p[1].ParameterType = D3D12_ROOT_PARAMETER_TYPE_UAV;
    p[1].Descriptor.ShaderRegister = 1;
    auto root = d.root(p, 2);
    D3D12_COMPUTE_PIPELINE_STATE_DESC desc{};
    desc.pRootSignature = root.Get();
    desc.CS = cs.bytes();
    PSO pso;
    check(d.gpu->CreateComputePipelineState(&desc, IID_PPV_ARGS(&pso)), "compute PSO");
    std::array<uint32_t, N> in{}, out{};
    Resource src = d.buffer(sizeof in, D3D12_HEAP_TYPE_UPLOAD);
    Resource dst = d.buffer(sizeof out, D3D12_HEAP_TYPE_DEFAULT);
    Resource read = d.buffer(sizeof out, D3D12_HEAP_TYPE_READBACK);
    for (uint32_t pass = 0; pass < 2; pass++) {
        for (unsigned i = 0; i < N; i++)
            in[i] = pass == 0 ? i * i + 7 : 0xffffffffu - i * 1234567u;
        Device::upload(src, in.data(), sizeof in);
        d.begin(pso);
        d.list->SetComputeRootSignature(root.Get());
        d.list->SetComputeRootShaderResourceView(0, src->GetGPUVirtualAddress());
        d.list->SetComputeRootUnorderedAccessView(1, dst->GetGPUVirtualAddress());
        d.list->Dispatch(N / 64, 1, 1);
        d.barrier(dst, D3D12_RESOURCE_STATE_UNORDERED_ACCESS, D3D12_RESOURCE_STATE_COPY_SOURCE);
        d.list->CopyResource(read.Get(), dst.Get());
        d.barrier(dst, D3D12_RESOURCE_STATE_COPY_SOURCE, D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
        d.commit();
        Device::download(read, out.data(), sizeof out);
        unsigned bad = 0;
        for (unsigned i = 0; i < N; i++)
            bad += (out[i] != in[i] * 3u + 1u);
        std::cout << "compute pass=" << pass << " words=" << N << " wrong=" << bad
                  << " word1000=" << out[1000] << '\n';
        if (bad)
            throw std::runtime_error("compute mismatch");
    }
}

// A read of the prior attachment becomes a distinct SRV, never an alias of the
// active render target. Valid only for the single-coverage passes in this test.
struct Render {
    Device& d;
    std::string dir;
    ComPtr<ID3D12RootSignature> root;
    ComPtr<ID3D12DescriptorHeap> rtvs, resources;
    Resource vertex, color, rect, read;
    Resource targets[2];
    D3D12_CPU_DESCRIPTOR_HANDLE rtv[2]{};
    D3D12_GPU_DESCRIPTOR_HANDLE srv[2]{};
    unsigned next = 0;
    Render(Device& device, std::string directory) : d(device), dir(std::move(directory)) {
        D3D12_DESCRIPTOR_RANGE range{D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 1, 1, 0, 0};
        D3D12_ROOT_PARAMETER p[5]{};
        p[0].ParameterType = D3D12_ROOT_PARAMETER_TYPE_SRV;
        p[0].ShaderVisibility = D3D12_SHADER_VISIBILITY_VERTEX;
        for (unsigned i = 1; i <= 2; i++) {
            p[i].ParameterType = D3D12_ROOT_PARAMETER_TYPE_CBV;
            p[i].Descriptor.ShaderRegister = i - 1;
            p[i].ShaderVisibility = D3D12_SHADER_VISIBILITY_PIXEL;
        }
        p[3].ParameterType = D3D12_ROOT_PARAMETER_TYPE_DESCRIPTOR_TABLE;
        p[3].DescriptorTable = {1, &range};
        p[3].ShaderVisibility = D3D12_SHADER_VISIBILITY_PIXEL;
        p[4].ParameterType = D3D12_ROOT_PARAMETER_TYPE_32BIT_CONSTANTS;
        p[4].Constants = {2, 0, 2};
        p[4].ShaderVisibility = D3D12_SHADER_VISIBILITY_VERTEX;
        root = d.root(p, 5, D3D12_ROOT_SIGNATURE_FLAG_ALLOW_INPUT_ASSEMBLER_INPUT_LAYOUT);
        vertex = d.buffer(256, D3D12_HEAP_TYPE_UPLOAD);
        color = d.buffer(256, D3D12_HEAP_TYPE_UPLOAD);
        rect = d.buffer(256, D3D12_HEAP_TYPE_UPLOAD);
        read = d.buffer(sizeof(Picture), D3D12_HEAP_TYPE_READBACK);
        const float vertices[] = {-1, -1, 1, -1, -1, 1};
        const float rgba[] = {1, .5f, .25f, 1};
        const float bounds[] = {16, 16, 32, 32};
        Device::upload(vertex, vertices, sizeof vertices);
        Device::upload(color, rgba, sizeof rgba);
        Device::upload(rect, bounds, sizeof bounds);
        D3D12_DESCRIPTOR_HEAP_DESC hd{D3D12_DESCRIPTOR_HEAP_TYPE_RTV, 2, D3D12_DESCRIPTOR_HEAP_FLAG_NONE,
                                      0};
        check(d.gpu->CreateDescriptorHeap(&hd, IID_PPV_ARGS(&rtvs)), "RTV heap");
        hd.Type = D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV;
        hd.Flags = D3D12_DESCRIPTOR_HEAP_FLAG_SHADER_VISIBLE;
        check(d.gpu->CreateDescriptorHeap(&hd, IID_PPV_ARGS(&resources)), "SRV heap");
        D3D12_RESOURCE_DESC tex{};
        tex.Dimension = D3D12_RESOURCE_DIMENSION_TEXTURE2D;
        tex.Width = tex.Height = side;
        tex.SampleDesc.Count = 1;
        tex.DepthOrArraySize = tex.MipLevels = 1;
        tex.Format = format;
        tex.Flags = D3D12_RESOURCE_FLAG_ALLOW_RENDER_TARGET;
        for (unsigned i = 0; i < 2; ++i) {
            targets[i] =
                d.resource(tex, D3D12_HEAP_TYPE_DEFAULT, D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE);
            rtv[i] = rtvs->GetCPUDescriptorHandleForHeapStart();
            rtv[i].ptr += i * d.gpu->GetDescriptorHandleIncrementSize(D3D12_DESCRIPTOR_HEAP_TYPE_RTV);
            d.gpu->CreateRenderTargetView(targets[i].Get(), nullptr, rtv[i]);
            const UINT step = d.gpu->GetDescriptorHandleIncrementSize(hd.Type);
            auto h = resources->GetCPUDescriptorHandleForHeapStart();
            h.ptr += i * step;
            srv[i] = resources->GetGPUDescriptorHandleForHeapStart();
            srv[i].ptr += i * step;
            d.gpu->CreateShaderResourceView(targets[i].Get(), nullptr, h);
        }
    }
    Picture draw(const char* v, const char* f, unsigned count = 3) {
        Shader vs(dir, v), ps(dir, f);
        auto pd = raster(root.Get(), vs, ps, format);
        PSO pso;
        check(d.gpu->CreateGraphicsPipelineState(&pd, IID_PPV_ARGS(&pso)), "graphics PSO");
        auto& dst = targets[next];
        d.begin(pso);
        d.barrier(dst, D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE, D3D12_RESOURCE_STATE_RENDER_TARGET);
        auto* cmd = d.list.Get();
        cmd->SetGraphicsRootSignature(root.Get());
        ID3D12DescriptorHeap* heaps[] = {resources.Get()};
        cmd->SetDescriptorHeaps(1, heaps);
        cmd->SetGraphicsRootShaderResourceView(0, vertex->GetGPUVirtualAddress());
        cmd->SetGraphicsRootConstantBufferView(1, color->GetGPUVirtualAddress());
        cmd->SetGraphicsRootConstantBufferView(2, rect->GetGPUVirtualAddress());
        cmd->SetGraphicsRootDescriptorTable(3, srv[1 - next]);
        const unsigned tiles[2] = {8, 4};
        cmd->SetGraphicsRoot32BitConstants(4, 2, tiles, 0);
        D3D12_VIEWPORT vp{0, 0, float(side), float(side), 0, 1};
        D3D12_RECT bounds{0, 0, side, side};
        cmd->RSSetViewports(1, &vp);
        cmd->RSSetScissorRects(1, &bounds);
        cmd->OMSetRenderTargets(1, &rtv[next], FALSE, nullptr);
        const float clear[] = {0, 0, 1, 1};
        cmd->ClearRenderTargetView(rtv[next], clear, 0, nullptr);
        cmd->IASetPrimitiveTopology(D3D_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
        cmd->DrawInstanced(count, 1, 0, 0);
        d.barrier(dst, D3D12_RESOURCE_STATE_RENDER_TARGET, D3D12_RESOURCE_STATE_COPY_SOURCE);
        D3D12_TEXTURE_COPY_LOCATION src{}, out{};
        src.pResource = dst.Get();
        src.Type = D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX;
        out.pResource = read.Get();
        out.Type = D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT;
        out.PlacedFootprint.Footprint = {format, side, side, 1, side * 4};
        cmd->CopyTextureRegion(&out, 0, 0, 0, &src, nullptr);
        d.barrier(dst, D3D12_RESOURCE_STATE_COPY_SOURCE, D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE);
        d.commit();
        next = 1 - next;
        Picture pic{};
        Device::download(read, pic.data(), sizeof pic);
        return pic;
    }
};

template <class Ref>
void validate(const std::string& label, const Picture& pic, Ref ref, int tolerance = 0,
              bool triangle = false) {
    unsigned checked = 0, bad = 0;
    int worst = 0;
    for (unsigned y = 0; y < side; y++)
        for (unsigned x = 0; x < side; x++) {
            if (triangle && x == y)
                continue;
            Pixel wanted = ref(x, y);
            int diff = 0;
            const auto& got = pic[y * side + x];
            for (unsigned c = 0; c < 4; c++)
                diff = std::max(diff, std::abs(int(got[c]) - int(wanted[c])));
            if (diff > tolerance && !bad)
                std::cerr << "first mismatch " << x << ',' << y << " got BGRA " << int(got[0]) << ','
                          << int(got[1]) << ',' << int(got[2]) << ',' << int(got[3]) << '\n';
            worst = std::max(worst, diff);
            bad += diff > tolerance;
            checked++;
        }
    std::cout << label << " checked=" << checked << " wrong=" << bad << " tolerance=" << tolerance
              << " max_delta=" << worst << '\n';
    if (bad)
        throw std::runtime_error("pixel mismatch");
}

void graphics(Device& d, const std::string& dir) {
    Render r(d, dir);
    for (auto v : {"tri_vertex_own", "tri_vertex_buffer"})
        for (auto f : {"tri_fragment_own", "tri_fragment_buffer"}) {
            auto pic = r.draw(v, f);
            validate(
                std::string(v) + "+" + f, pic,
                [](unsigned x, unsigned y) {
                    return x < y ? Pixel{64, 128, 255, 255} : Pixel{255, 0, 0, 255};
                },
                0, true);
        }
    const float varied[] = {.125f, .75f, .5f, 1};
    Device::upload(r.color, varied, sizeof varied);
    const float inverted[] = {1, 1, 1, -1, -1, 1};
    Device::upload(r.vertex, inverted, sizeof inverted);
    validate(
        "changed vertex and color buffers", r.draw("tri_vertex_buffer", "tri_fragment_buffer"),
        [](unsigned x, unsigned y) { return x > y ? Pixel{128, 191, 32, 255} : Pixel{255, 0, 0, 255}; },
        0, true);
    validate("two identical triangles", r.draw("whole_vertex_twice", "tri_fragment_own", 6),
             [](unsigned, unsigned) { return Pixel{64, 128, 255, 255}; });
    validate("8x4 tiles", r.draw("tiles_vertex", "tri_fragment_own", 8 * 4 * 6),
             [](unsigned, unsigned) { return Pixel{64, 128, 255, 255}; });
    auto coords = r.draw("whole_vertex", "surface_coords");
    validate("position to color", coords,
             [](unsigned x, unsigned y) { return Pixel{0, uint8_t(y), uint8_t(x), 255}; });
    auto capture = r.draw("whole_vertex", "surface_capture");
    validate("texture read and dimensions", capture,
             [](unsigned x, unsigned y) { return Pixel{64, uint8_t(y), uint8_t(x), 64}; });
    auto fetch = r.draw("whole_vertex", "fetch_fragment");
    validate("read prior attachment", fetch,
             [](unsigned x, unsigned y) { return Pixel{64, uint8_t(y), uint8_t(x + 64), 255}; });
    auto route = r.draw("whole_vertex", "route_fetch");
    validate("swizzle prior attachment", route,
             [](unsigned x, unsigned y) { return Pixel{64, uint8_t(x + 64), uint8_t(y), 255}; });
    auto card = r.draw("whole_vertex", "fetch_rounded");
    validate(
        "rounded card fetch blend", card,
        [&](unsigned x, unsigned y) {
            float a = std::fabs(x + .5f - 32) - 8, b = std::fabs(y + .5f - 32) - 8;
            float dist =
                std::hypot(std::max(a, 0.f), std::max(b, 0.f)) + std::min(std::max(a, b), 0.f) - 8;
            float alpha = std::clamp(.5f - dist, 0.f, 1.f) * .5f;
            Pixel p = route[y * side + x];
            const float bgra[] = {.75f, .5f, .25f, 1};
            for (unsigned i = 0; i < 4; i++)
                p[i] = uint8_t(std::lround(255 * bgra[i] * alpha + p[i] * (1 - alpha)));
            return p;
        },
        1);
}
} // namespace

int main(int argc, char** argv) {
    std::cout << std::unitbuf;
    if (argc < 2 || argc > 3) {
        std::cerr << "usage: metald3d-replay SHADER_DIR [ADAPTER_SUBSTRING]\n";
        return 2;
    }
    try {
        Device d(argc == 3 ? argv[2] : "Adreno");
        compute(d, argv[1]);
        graphics(d, argv[1]);
        TextureCompute images(d, argv[1]);
        images.grid();
        images.planes();
        mrt(d, argv[1]);
        multisample(d, argv[1]);
        std::cout << "entries=" << Shader::loaded.size();
        for (const auto& n : Shader::loaded)
            std::cout << ' ' << n;
        std::cout << '\n';
        if (Shader::loaded.size() != 23)
            throw std::runtime_error("incomplete fixture coverage");
        if (!d.totalTicks)
            throw std::runtime_error("no hardware timestamps");
        std::cout << "PASS submissions=" << d.serial << " gpu_ticks=" << d.totalTicks
                  << " gpu_ms=" << d.totalTicks * 1000. / d.frequency << '\n';
    } catch (const std::exception& e) {
        std::cerr << "FAIL " << e.what() << '\n';
        return 1;
    }
}
