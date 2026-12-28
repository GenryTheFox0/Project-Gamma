// Real D3D12 resolve on a synthetic, colour-coded surface. No game, swap
// chain, game assets, on-screen output or runtime cache are involved.
#include "gpu/ext.h"
#include <algorithm>
#include <cassert>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iterator>

namespace gpu {
#define LOGR(...) ((void)0)
// STATE_FUNCTIONS
#undef LOGR

bool checkSelection() {
    State s;
    s.regs[kRbSurfaceInfo-kRegFirst] = 0x0a020280;
    s.regs[kRbColorInfo-kRegFirst] = 0x400;
    s.regs[kPaScWindowScissorBr-kRegFirst] = (360u << 16) | 640u;
    Target t;
    t.surface = {1024,0,1,1280};
    t.width = 1280;
    t.height = 720;
    ResolveArgs r;
    r.rect = {0,0,640,360};
    r.dst_pitch = 640;
    r.dst_height = 360;
    r.dst_base = 0x15d3f000;
    r.swap = true;
    auto active = [&] { return GammaSkylineResolve(s,t,r); };
    if (std::getenv("GAMMA_COMPARE_SPLIT_FX")) {
        assert(!active());
        std::puts("PASS separate targets bypass the skyline resolve");
        return false;
    }
    assert(active());
    r.swap = false;
    r.dst_base = 0x12345000;
    assert(active());
    auto reject = [&](auto& value, auto other) {
        auto original = value;
        value = other;
        assert(!active());
        value = original;
    };
    reject(r.source,4);
    reject(r.dst_format,22);
    reject(r.dst_faces,6);
    reject(r.dst_pitch,1280);
    reject(r.dst_height,720);
    reject(r.dst_x,2);
    reject(r.dst_y,2);
    reject(r.rect.x1,1);
    reject(r.rect.y1,1);
    reject(r.rect.x2,320);
    reject(r.rect.y2,180);
    reject(t.depth,true);
    reject(t.surface.base,0);
    reject(t.samples,4);
    reject(t.width,640);
    reject(t.height,360);
    reject(s.regs[kRbSurfaceInfo-kRegFirst],0x14000500);
    reject(s.regs[kRbColorInfo-kRegFirst],0x401);
    reject(s.regs[kRbDepthInfo-kRegFirst],1);
    reject(s.tiled_width,1280);
    reject(s.tiled_height,720);
    assert(active());
    std::puts("PASS skyline, relocated texture, component swap and 21 unrelated cases");
    return true;
}
}

using Microsoft::WRL::ComPtr;
#define CHECK(expr) do { HRESULT hr = (expr); if (FAILED(hr)) { \
    std::fprintf(stderr, "%s:%d: %s failed: 0x%08lx\n", __FILE__, __LINE__, #expr, hr); std::exit(2); \
} } while(false)

static std::vector<char> binary(const char* name) {
    std::ifstream in(name, std::ios::binary);
    assert(in.good());
    return {std::istreambuf_iterator<char>(in), {}};
}

static constexpr auto format = DXGI_FORMAT_R8G8B8A8_UNORM;
static void verify(ID3D12Device* device, unsigned w, unsigned h, bool skyline) {
    const unsigned sw = w*2, sh = h*2;
    auto make = [&](unsigned width, unsigned height, D3D12_HEAP_TYPE type, D3D12_RESOURCE_STATES state) {
        const bool tex = type == D3D12_HEAP_TYPE_DEFAULT;
        D3D12_RESOURCE_DESC d{};
        d.Dimension = tex ? D3D12_RESOURCE_DIMENSION_TEXTURE2D : D3D12_RESOURCE_DIMENSION_BUFFER;
        d.Width = tex ? width : width*height*4;
        d.Height = tex ? height : 1;
        d.MipLevels = d.DepthOrArraySize = d.SampleDesc.Count = 1;
        d.Format = tex ? format : DXGI_FORMAT_UNKNOWN;
        d.Layout = tex ? D3D12_TEXTURE_LAYOUT_UNKNOWN : D3D12_TEXTURE_LAYOUT_ROW_MAJOR;
        if (state == D3D12_RESOURCE_STATE_RENDER_TARGET) d.Flags = D3D12_RESOURCE_FLAG_ALLOW_RENDER_TARGET;
        D3D12_HEAP_PROPERTIES heap{type};
        ComPtr<ID3D12Resource> res;
        CHECK(device->CreateCommittedResource(&heap,D3D12_HEAP_FLAG_NONE,&d,state,nullptr,IID_PPV_ARGS(&res)));
        return res;
    };
    assert((w*4)%256 == 0);
    auto src = make(sw,sh,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_COPY_DEST);
    auto dst = make(w,h,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_RENDER_TARGET);
    auto upload = make(sw,sh,D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ);
    auto read = make(w,h,D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);
    uint8_t* bytes = nullptr;
    CHECK(upload->Map(0,nullptr,reinterpret_cast<void**>(&bytes)));
    // Every 2x2 square has distinct samples with exact integer means.
    // Red and green mark the quadrants. Blue and alpha vary per sample.
    for (unsigned y=0;y<sh;y++) for(unsigned x=0;x<sw;x++) {
        auto* p = bytes+(y*sw+x)*4;
        p[0] = x>=w ? 240 : 12;
        p[1] = y>=h ? 210 : 30;
        p[2] = 4*((x/2+y/2)%60) + 2*(x%2) + 4*(y%2);
        p[3] = 48*(x%2+2*(y%2));
    }
    upload->Unmap(0,nullptr);
    auto descriptors = [&](D3D12_DESCRIPTOR_HEAP_TYPE type, D3D12_DESCRIPTOR_HEAP_FLAGS flags) {
        D3D12_DESCRIPTOR_HEAP_DESC desc{type,1,flags,0};
        ComPtr<ID3D12DescriptorHeap> heap;
        CHECK(device->CreateDescriptorHeap(&desc,IID_PPV_ARGS(&heap)));
        return heap;
    };
    auto srv = descriptors(D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV,D3D12_DESCRIPTOR_HEAP_FLAG_SHADER_VISIBLE);
    auto rtv = descriptors(D3D12_DESCRIPTOR_HEAP_TYPE_RTV,D3D12_DESCRIPTOR_HEAP_FLAG_NONE);
    auto target = rtv->GetCPUDescriptorHandleForHeapStart();
    device->CreateShaderResourceView(src.Get(),nullptr,srv->GetCPUDescriptorHandleForHeapStart());
    device->CreateRenderTargetView(dst.Get(),nullptr,target);
    D3D12_DESCRIPTOR_RANGE range{D3D12_DESCRIPTOR_RANGE_TYPE_SRV,1,0,0,0};
    D3D12_ROOT_PARAMETER params[2]{};
    params[0].ParameterType = D3D12_ROOT_PARAMETER_TYPE_32BIT_CONSTANTS;
    params[0].Constants = {0,0,8};
    params[1].ParameterType = D3D12_ROOT_PARAMETER_TYPE_DESCRIPTOR_TABLE;
    params[1].DescriptorTable = {1,&range};
    D3D12_ROOT_SIGNATURE_DESC rd{2,params,0,nullptr,D3D12_ROOT_SIGNATURE_FLAG_NONE};
    ComPtr<ID3DBlob> blob;
    CHECK(D3D12SerializeRootSignature(&rd,D3D_ROOT_SIGNATURE_VERSION_1,&blob,nullptr));
    ComPtr<ID3D12RootSignature> root;
    CHECK(device->CreateRootSignature(0,blob->GetBufferPointer(),blob->GetBufferSize(),IID_PPV_ARGS(&root)));
    auto vs = binary(skyline?"skyline_vs.dxil":"stock_vs.dxil");
    auto ps = binary(skyline?"skyline_ps.dxil":"stock_ps.dxil");
    D3D12_GRAPHICS_PIPELINE_STATE_DESC psoDesc{};
    psoDesc.pRootSignature = root.Get();
    psoDesc.VS = {vs.data(),vs.size()};
    psoDesc.PS = {ps.data(),ps.size()};
    psoDesc.BlendState.RenderTarget[0].RenderTargetWriteMask = D3D12_COLOR_WRITE_ENABLE_ALL;
    psoDesc.SampleMask = UINT_MAX;
    psoDesc.RasterizerState.FillMode = D3D12_FILL_MODE_SOLID;
    psoDesc.RasterizerState.CullMode = D3D12_CULL_MODE_NONE;
    psoDesc.PrimitiveTopologyType = D3D12_PRIMITIVE_TOPOLOGY_TYPE_TRIANGLE;
    psoDesc.NumRenderTargets = psoDesc.SampleDesc.Count = 1;
    psoDesc.RTVFormats[0] = format;
    ComPtr<ID3D12PipelineState> pso;
    CHECK(device->CreateGraphicsPipelineState(&psoDesc,IID_PPV_ARGS(&pso)));
    ComPtr<ID3D12CommandQueue> queue;
    ComPtr<ID3D12CommandAllocator> alloc;
    ComPtr<ID3D12GraphicsCommandList> list;
    D3D12_COMMAND_QUEUE_DESC q{};
    CHECK(device->CreateCommandQueue(&q,IID_PPV_ARGS(&queue)));
    CHECK(device->CreateCommandAllocator(q.Type,IID_PPV_ARGS(&alloc)));
    CHECK(device->CreateCommandList(0,q.Type,alloc.Get(),pso.Get(),IID_PPV_ARGS(&list)));
    auto transition = [&](ID3D12Resource* res, D3D12_RESOURCE_STATES before, D3D12_RESOURCE_STATES after) {
        D3D12_RESOURCE_BARRIER b{};
        b.Transition = {res,0,before,after};
        list->ResourceBarrier(1,&b);
    };
    D3D12_TEXTURE_COPY_LOCATION up{upload.Get(),D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT};
    up.PlacedFootprint.Footprint = {format,sw,sh,1,sw*4};
    D3D12_TEXTURE_COPY_LOCATION from{src.Get(),D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX};
    list->CopyTextureRegion(&from,0,0,0,&up,nullptr);
    transition(src.Get(),D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE);
    list->SetGraphicsRootSignature(root.Get());
    ID3D12DescriptorHeap* hptr = srv.Get();
    list->SetDescriptorHeaps(1,&hptr);
    float cb[] = {0,0,float(w),float(h),1,0,0,1};
    list->SetGraphicsRoot32BitConstants(0,8,cb,0);
    list->SetGraphicsRootDescriptorTable(1,srv->GetGPUDescriptorHandleForHeapStart());
    list->OMSetRenderTargets(1,&target,FALSE,nullptr);
    D3D12_VIEWPORT vp{0,0,float(w),float(h),0,1};
    D3D12_RECT rect{0,0,LONG(w),LONG(h)};
    list->RSSetViewports(1,&vp);
    list->RSSetScissorRects(1,&rect);
    list->IASetPrimitiveTopology(D3D_PRIMITIVE_TOPOLOGY_TRIANGLESTRIP);
    list->DrawInstanced(4,1,0,0);
    transition(dst.Get(),D3D12_RESOURCE_STATE_RENDER_TARGET,D3D12_RESOURCE_STATE_COPY_SOURCE);
    D3D12_TEXTURE_COPY_LOCATION result{dst.Get(),D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX};
    D3D12_TEXTURE_COPY_LOCATION back{read.Get(),D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT};
    back.PlacedFootprint.Footprint = {format,w,h,1,w*4};
    list->CopyTextureRegion(&back,0,0,0,&result,nullptr);
    CHECK(list->Close());
    ID3D12CommandList* ptr = list.Get();
    queue->ExecuteCommandLists(1,&ptr);
    ComPtr<ID3D12Fence> fence;
    CHECK(device->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&fence)));
    CHECK(queue->Signal(fence.Get(),1));
    HANDLE event = CreateEventW(nullptr,FALSE,FALSE,nullptr);
    assert(event);
    CHECK(fence->SetEventOnCompletion(1,event));
    assert(WaitForSingleObject(event,15000) == WAIT_OBJECT_0);
    CloseHandle(event);
    CHECK(read->Map(0,nullptr,reinterpret_cast<void**>(&bytes)));
    unsigned errors = 0;
    for (unsigned y=0;y<h;y++) for(unsigned x=0;x<w;x++) {
        auto* p = bytes+(y*w+x)*4;
        unsigned b = skyline ? 4*((x+y)%60)+3 : 4*((x/2+y/2)%60)+2*(x%2)+4*(y%2);
        unsigned a = skyline ? 72 : 48*(x%2+2*(y%2));
        if (p[0] != (skyline && 2*x>=w ? 240 : 12) || p[1] != (skyline && 2*y>=h ? 210 : 30) ||
            p[2] != b || p[3] != a) errors++;
    }
    read->Unmap(0,nullptr);
    std::printf("D3D12 %s %ux%u -> %ux%u: %u mismatches / %u pixels\n",
                skyline?"2x2 all quadrants":"baseline upper left",sw,sh,w,h,errors,w*h);
    assert(!errors);
}

int main() {
    if (!gpu::checkSelection()) return 0;
    ComPtr<ID3D12Device> device;
    CHECK(D3D12CreateDevice(nullptr,D3D_FEATURE_LEVEL_11_0,IID_PPV_ARGS(&device)));
    verify(device.Get(),960,540,false);
    verify(device.Get(),640,360,true);
    verify(device.Get(),960,540,true);
    verify(device.Get(),1280,720,true);
}
