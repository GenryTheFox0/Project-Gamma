// A hidden Direct3D 9 hardware device for the legacy renderer tests.
#pragma once
#include "test_headers.hpp"
#include <d3d9.h>
#include <wrl/client.h>

using Microsoft::WRL::ComPtr;
static void check(HRESULT hr,const char* expr) {
    if (FAILED(hr)) { std::fprintf(stderr,"FAIL %s HRESULT=%08lx\n",expr,hr); std::exit(2); }
}
#define REQUIRE(expr) check((expr),#expr)
struct Device9 {
    ComPtr<IDirect3D9> api;
    ComPtr<IDirect3DDevice9> dev;
    D3DADAPTER_IDENTIFIER9 identity{};
    HWND hwnd=nullptr;
    void open(unsigned width,unsigned height) {
        api.Attach(Direct3DCreate9(D3D_SDK_VERSION));assert(api);
        REQUIRE(api->GetAdapterIdentifier(0,0,&identity));
        hwnd=CreateWindowExW(0,L"STATIC",L"",WS_POPUP,0,0,width,height,nullptr,nullptr,GetModuleHandleW(nullptr),nullptr);
        assert(hwnd);
        D3DPRESENT_PARAMETERS pp{};pp.Windowed=TRUE;pp.SwapEffect=D3DSWAPEFFECT_DISCARD;pp.hDeviceWindow=hwnd;
        pp.BackBufferWidth=width;pp.BackBufferHeight=height;pp.BackBufferFormat=D3DFMT_X8R8G8B8;
        REQUIRE(api->CreateDevice(0,D3DDEVTYPE_HAL,hwnd,D3DCREATE_HARDWARE_VERTEXPROCESSING|D3DCREATE_FPU_PRESERVE,&pp,&dev));
    }
    ~Device9(){dev.Reset();if(hwnd)DestroyWindow(hwnd);}
};
