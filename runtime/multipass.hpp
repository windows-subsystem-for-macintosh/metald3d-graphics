// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "textures.hpp"

namespace md {
inline D3D12_GRAPHICS_PIPELINE_STATE_DESC raster(ID3D12RootSignature* root, Shader& vs, Shader& ps,
                                                 DXGI_FORMAT format) {
    D3D12_GRAPHICS_PIPELINE_STATE_DESC pd{};
    pd.pRootSignature = root;
    pd.VS = vs.bytes();
    pd.PS = ps.bytes();
    pd.SampleMask = UINT32_MAX;
    auto& blend = pd.BlendState.RenderTarget[0];
    blend.SrcBlend = blend.SrcBlendAlpha = D3D12_BLEND_ONE;
    blend.DestBlend = blend.DestBlendAlpha = D3D12_BLEND_ZERO;
    blend.BlendOp = blend.BlendOpAlpha = D3D12_BLEND_OP_ADD;
    blend.LogicOp = D3D12_LOGIC_OP_NOOP;
    blend.RenderTargetWriteMask = D3D12_COLOR_WRITE_ENABLE_ALL;
    pd.RasterizerState.FillMode = D3D12_FILL_MODE_SOLID;
    pd.RasterizerState.CullMode = D3D12_CULL_MODE_NONE;
    pd.RasterizerState.DepthClipEnable = TRUE;
    pd.DepthStencilState.DepthFunc = D3D12_COMPARISON_FUNC_ALWAYS;
    pd.PrimitiveTopologyType = D3D12_PRIMITIVE_TOPOLOGY_TYPE_TRIANGLE;
    pd.NumRenderTargets = 1;
    pd.RTVFormats[0] = format;
    pd.SampleDesc.Count = 1;
    return pd;
}

inline void viewport(ID3D12GraphicsCommandList* list, UINT side) {
    D3D12_VIEWPORT vp{0, 0, float(side), float(side), 0, 1};
    D3D12_RECT bounds{0, 0, LONG(side), LONG(side)};
    list->RSSetViewports(1, &vp);
    list->RSSetScissorRects(1, &bounds);
    list->IASetPrimitiveTopology(D3D_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
}

// Keep all three attachments resident in two alternating sets; read and
// write distinct sets. Only draws with a single fragment per pixel per pass.
inline void mrt(Device& d, const std::string& dir) {
    constexpr unsigned side = 64, pixels = side * side;
    constexpr auto rt = D3D12_RESOURCE_STATE_RENDER_TARGET;
    constexpr auto sr = D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE;
    constexpr auto copy = D3D12_RESOURCE_STATE_COPY_SOURCE;
    constexpr DXGI_FORMAT formats[] = {DXGI_FORMAT_R16G16B16A16_FLOAT, DXGI_FORMAT_R16G16B16A16_FLOAT,
                                       DXGI_FORMAT_R32_FLOAT};
    D3D12_DESCRIPTOR_RANGE range{D3D12_DESCRIPTOR_RANGE_TYPE_SRV, 3, 1, 0, 0};
    D3D12_ROOT_PARAMETER p[2]{};
    p[0].ParameterType = D3D12_ROOT_PARAMETER_TYPE_CBV;
    p[0].ShaderVisibility = D3D12_SHADER_VISIBILITY_PIXEL;
    p[1].ParameterType = D3D12_ROOT_PARAMETER_TYPE_DESCRIPTOR_TABLE;
    p[1].DescriptorTable = {1, &range};
    p[1].ShaderVisibility = D3D12_SHADER_VISIBILITY_PIXEL;
    auto root = d.root(p, 2);
    Heap views(d, D3D12_DESCRIPTOR_HEAP_TYPE_RTV, 6), srvs(d, D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV, 6);
    Resource targets[6], read[3];
    for (unsigned i = 0; i < 6; i++) {
        targets[i] = texture(d, side, side, formats[i % 3], D3D12_RESOURCE_FLAG_ALLOW_RENDER_TARGET, sr);
        d.gpu->CreateRenderTargetView(targets[i].Get(), nullptr, views.cpu(i));
        d.gpu->CreateShaderResourceView(targets[i].Get(), nullptr, srvs.cpu(i));
        if (i < 3)
            read[i] = d.buffer(pixels * (i == 2 ? 4 : 8), D3D12_HEAP_TYPE_READBACK);
    }
    auto colors = d.buffer(256, D3D12_HEAP_TYPE_UPLOAD);
    const float values[] = {.125f, .25f, .5f, .125f};
    Device::upload(colors, values, sizeof values);
    Shader vs(dir, "whole_vertex");
    const char* cases[] = {"seed_three", "carry_three", "carry_three_short", "carry_three_read0"};
    for (unsigned pass = 0; pass < 4; pass++) {
        Shader ps(dir, cases[pass]);
        auto desc = raster(root.Get(), vs, ps, formats[0]);
        desc.NumRenderTargets = 3;
        desc.RTVFormats[1] = formats[1];
        desc.RTVFormats[2] = formats[2];
        PSO pipeline;
        check(d.gpu->CreateGraphicsPipelineState(&desc, IID_PPV_ARGS(&pipeline)), cases[pass]);
        const UINT base = (pass % 2) * 3;
        d.begin(pipeline);
        for (unsigned i = 0; i < 3; i++)
            d.barrier(targets[base + i], sr, rt);
        auto* cmd = d.list.Get();
        cmd->SetGraphicsRootSignature(root.Get());
        srvs.bind(d);
        cmd->SetGraphicsRootConstantBufferView(0, colors->GetGPUVirtualAddress());
        cmd->SetGraphicsRootDescriptorTable(1, srvs.gpu(3 - base));
        auto handle = views.cpu(base);
        cmd->OMSetRenderTargets(3, &handle, TRUE, nullptr);
        viewport(cmd, side);
        cmd->DrawInstanced(3, 1, 0, 0);
        for (unsigned i = 0; i < 3; i++) {
            d.barrier(targets[base + i], rt, copy);
            copy_texture(d, targets[base + i], read[i], side, side, formats[i], side * (i == 2 ? 4 : 8),
                         true);
            d.barrier(targets[base + i], copy, sr);
        }
        d.commit();
        // Raw IEEE binary16 bits for [0,1/8,1/4,3/8,1/2,5/8,7/8,1].
        using H = std::array<uint16_t, 4>;
        const H c0[] = {{0, 0, 0, 0x3c00},
                        {0x3400, 0x3400, 0x3600, 0x3c00},
                        {0x3600, 0x3400, 0x3900, 0x3c00},
                        {0x3640, 0x3800, 0x3b00, 0x3c00}};
        const uint16_t reds[] = {0x3000, 0x3400, 0x3600, 0x3800};
        const H c1 = {reds[pass], 0x3400, 0x3800, uint16_t(pass ? 0x3c00 : 0x3000)};
        std::vector<H> a(pixels), b(pixels);
        std::vector<float> c(pixels);
        Device::download(read[0], a.data(), pixels * sizeof(H));
        Device::download(read[1], b.data(), pixels * sizeof(H));
        Device::download(read[2], c.data(), pixels * sizeof(float));
        unsigned wrong = 0;
        for (unsigned i = 0; i < pixels; i++) {
            wrong += a[i] != c0[pass];
            wrong += b[i] != c1;
            wrong += c[i] != .125f + pass * .25f;
        }
        verify_count(cases[pass], pixels * 3, wrong);
    }
}

inline void multisample(Device& d, const std::string& dir) {
    constexpr unsigned side = 64, samples = 4;
    constexpr auto fmt = DXGI_FORMAT_B8G8R8A8_UNORM;
    D3D12_FEATURE_DATA_MULTISAMPLE_QUALITY_LEVELS q{fmt, samples,
                                                    D3D12_MULTISAMPLE_QUALITY_LEVELS_FLAG_NONE, 0};
    check(d.gpu->CheckFeatureSupport(D3D12_FEATURE_MULTISAMPLE_QUALITY_LEVELS, &q, sizeof q), "4x MSAA");
    if (!q.NumQualityLevels)
        throw std::runtime_error("4x BGRA8 unavailable");
    auto root = d.root(nullptr, 0, D3D12_ROOT_SIGNATURE_FLAG_ALLOW_INPUT_ASSEMBLER_INPUT_LAYOUT);
    Shader vs(dir, "route_vertex"), ps(dir, "route_seed");
    auto desc = raster(root.Get(), vs, ps, fmt);
    desc.SampleDesc.Count = samples;
    desc.RasterizerState.MultisampleEnable = TRUE;
    D3D12_INPUT_ELEMENT_DESC attr{
        "TEXCOORD", 0, DXGI_FORMAT_R8G8_UINT, 0, 0, D3D12_INPUT_CLASSIFICATION_PER_VERTEX_DATA, 0};
    desc.InputLayout = {&attr, 1};
    PSO pipeline;
    check(d.gpu->CreateGraphicsPipelineState(&desc, IID_PPV_ARGS(&pipeline)), "multisample PSO");
    auto rt = texture(d, side, side, fmt, D3D12_RESOURCE_FLAG_ALLOW_RENDER_TARGET,
                      D3D12_RESOURCE_STATE_RENDER_TARGET, samples);
    auto dst = texture(d, side, side, fmt, D3D12_RESOURCE_FLAG_NONE, D3D12_RESOURCE_STATE_RESOLVE_DEST);
    auto read = d.buffer(side * side * 4, D3D12_HEAP_TYPE_READBACK);
    Heap view(d, D3D12_DESCRIPTOR_HEAP_TYPE_RTV, 1);
    auto handle = view.cpu(0);
    d.gpu->CreateRenderTargetView(rt.Get(), nullptr, handle);
    auto input = d.buffer(256, D3D12_HEAP_TYPE_UPLOAD);
    uint8_t attributes[] = {13, 57, 0, 0, 13, 57, 0, 0, 13, 57, 0, 0};
    Device::upload(input, attributes, sizeof attributes);
    D3D12_VERTEX_BUFFER_VIEW binding{input->GetGPUVirtualAddress(), sizeof attributes, 4};
    d.begin(pipeline);
    auto* cmd = d.list.Get();
    cmd->SetGraphicsRootSignature(root.Get());
    viewport(cmd, side);
    cmd->OMSetRenderTargets(1, &handle, FALSE, nullptr);
    cmd->IASetVertexBuffers(0, 1, &binding);
    cmd->DrawInstanced(3, 1, 0, 0);
    d.barrier(rt, D3D12_RESOURCE_STATE_RENDER_TARGET, D3D12_RESOURCE_STATE_RESOLVE_SOURCE);
    cmd->ResolveSubresource(dst.Get(), 0, rt.Get(), 0, fmt);
    d.barrier(dst, D3D12_RESOURCE_STATE_RESOLVE_DEST, D3D12_RESOURCE_STATE_COPY_SOURCE);
    copy_texture(d, dst, read, side, side, fmt, side * 4, true);
    d.commit();
    std::vector<uint8_t> data(side * side * 4);
    Device::download(read, data.data(), data.size());
    unsigned bad = 0;
    for (unsigned i = 0; i < data.size(); i += 4) {
        bad += std::abs(int(data[i]) - 96) > 1 || data[i + 1] != 57 || data[i + 2] != 13 ||
               data[i + 3] != 255;
    }
    std::cout << "resolved BGRA=" << int(data[0]) << ',' << int(data[1]) << ',' << int(data[2]) << ','
              << int(data[3]) << '\n';
    verify_count("vertex attribute + sample index + 4x resolve", side * side, bad);
}
} // namespace md
