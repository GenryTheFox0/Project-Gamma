// Standalone software D3D12. No window, swap chain, title files or player profile.
#include "gpu/ext.h"
#include "page_pool.hpp"
#include <dxgi1_6.h>
#include <array>
#include <atomic>
#include <bit>
#include <cassert>
#include <cmath>
#include <cstdio>
#include <functional>
#include <thread>
#include <utility>
#include <unordered_map>
#include <unordered_set>
#include <random>
using Microsoft::WRL::ComPtr;
using namespace gpu;
// @@FORMATS@@
namespace gamma_formats {
constexpr bool trace=false;
std::atomic<uint64_t> vertexHits, vertexBytes;
}
constexpr uint32_t kQuerySlots = 4096;
#define LOGE(...) ((void)0)
#define LOGR(...) ((void)0)
bool GammaUseKeys() { return false; }
#define CHECK(condition) do { if (!(condition)) { std::fprintf(stderr,"FAIL line %d: %s\n",__LINE__,#condition); std::abort(); } } while (0)
#define OK(expr) CHECK(SUCCEEDED(expr))

// @@SHARED@@

struct TestDevice {
    ID3D12Device* inner;
    uint64_t limit = UINT64_MAX;
    HRESULT CreateCommittedResource(const D3D12_HEAP_PROPERTIES* props, D3D12_HEAP_FLAGS flags,
            const D3D12_RESOURCE_DESC* desc, D3D12_RESOURCE_STATES state,
            const D3D12_CLEAR_VALUE* clear, REFIID id, void** out) {
        if (desc->Width > limit) return E_OUTOFMEMORY;
        return inner->CreateCommittedResource(props, flags, desc, state, clear, id, out);
    }
};

struct Warp {
    ComPtr<ID3D12Device> device;
    ComPtr<ID3D12CommandQueue> queue;
    ComPtr<ID3D12CommandAllocator> alloc;
    ComPtr<ID3D12GraphicsCommandList> cl;
    ComPtr<ID3D12DescriptorHeap> rtv, dsv;
    ComPtr<ID3D12Fence> fence;
    uint64_t done = 0;
    HANDLE event = nullptr;
    Warp() {
        ComPtr<IDXGIFactory4> factory;
        ComPtr<IDXGIAdapter> adapter;
        OK(CreateDXGIFactory1(IID_PPV_ARGS(&factory)));
        OK(factory->EnumWarpAdapter(IID_PPV_ARGS(&adapter)));
        OK(D3D12CreateDevice(adapter.Get(), D3D_FEATURE_LEVEL_11_0, IID_PPV_ARGS(&device)));
        D3D12_COMMAND_QUEUE_DESC q{};
        OK(device->CreateCommandQueue(&q, IID_PPV_ARGS(&queue)));
        OK(device->CreateCommandAllocator(D3D12_COMMAND_LIST_TYPE_DIRECT, IID_PPV_ARGS(&alloc)));
        OK(device->CreateCommandList(0, D3D12_COMMAND_LIST_TYPE_DIRECT, alloc.Get(), nullptr, IID_PPV_ARGS(&cl)));
        D3D12_DESCRIPTOR_HEAP_DESC heap{D3D12_DESCRIPTOR_HEAP_TYPE_RTV,64};
        OK(device->CreateDescriptorHeap(&heap, IID_PPV_ARGS(&rtv)));
        heap.Type = D3D12_DESCRIPTOR_HEAP_TYPE_DSV;
        OK(device->CreateDescriptorHeap(&heap, IID_PPV_ARGS(&dsv)));
        OK(device->CreateFence(0, D3D12_FENCE_FLAG_NONE, IID_PPV_ARGS(&fence)));
        event = CreateEventW(nullptr, FALSE, FALSE, nullptr);
        CHECK(event);
    }
    void submit() {
        OK(cl->Close());
        ID3D12CommandList* lists[]{cl.Get()};
        queue->ExecuteCommandLists(1, lists);
        OK(queue->Signal(fence.Get(), ++done));
        OK(fence->SetEventOnCompletion(done, event));
        CHECK(WaitForSingleObject(event, 10000) == WAIT_OBJECT_0);
        OK(device->GetDeviceRemovedReason());
        CHECK(fence->GetCompletedValue() == done);
        OK(alloc->Reset());
        OK(cl->Reset(alloc.Get(), nullptr));
    }
    ComPtr<ID3D12Resource> staging(uint64_t bytes) {
        ComPtr<ID3D12Resource> r;
        auto d = BufferDesc(bytes);
        D3D12_HEAP_PROPERTIES hp{D3D12_HEAP_TYPE_READBACK};
        OK(device->CreateCommittedResource(&hp, D3D12_HEAP_FLAG_NONE, &d, D3D12_RESOURCE_STATE_COPY_DEST, nullptr, IID_PPV_ARGS(&r)));
        return r;
    }
    ~Warp() { CloseHandle(event); }
};

// @@BOTH@@

int main() {
    std::setvbuf(stdout, nullptr, _IONBF, 0);
    prior::exerciseDescriptors();
    fixed::exerciseDescriptors();
    Warp w;
    prior::exerciseGpu(w);
    fixed::exerciseGpu(w);
    std::printf("PASS residency WARP fences=%llu\n", w.done);
}
