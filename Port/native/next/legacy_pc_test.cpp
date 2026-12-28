#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <d3d9.h>
#include <d3d10_1.h>
#include <d3d11_1.h>
#include <d3dcompiler.h>
#include <wrl/client.h>
#include <array>
#include <cassert>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <vector>
#include "legacy_pc_sm4.hpp"
using Microsoft::WRL::ComPtr;
namespace fs=std::filesystem;
static void check(HRESULT hr,const char* expr) {
    if (FAILED(hr)) { std::fprintf(stderr,"FAIL %s HRESULT=%08lx\n",expr,hr); std::exit(2); }
}
#define REQUIRE(expr) check((expr),#expr)
struct Modern {
    ComPtr<ID3D11Device1> dev;
    ComPtr<ID3D11DeviceContext1> ctx;
    ComPtr<ID3D10Device1> native;
    bool minor = false;
    void init(bool use41) {
        minor=use41;
        D3D_FEATURE_LEVEL level=use41?D3D_FEATURE_LEVEL_10_1:D3D_FEATURE_LEVEL_10_0,got{};
        ComPtr<ID3D11Device> d; ComPtr<ID3D11DeviceContext> c;
        REQUIRE(D3D11CreateDevice(nullptr,D3D_DRIVER_TYPE_HARDWARE,nullptr,D3D11_CREATE_DEVICE_BGRA_SUPPORT,
                                  &level,1,D3D11_SDK_VERSION,&d,&got,&c));
        assert(got==level);
        REQUIRE(d.As(&dev)); REQUIRE(c.As(&ctx));
        D3D11_FEATURE_DATA_D3D11_OPTIONS flags{};
        REQUIRE(dev->CheckFeatureSupport(D3D11_FEATURE_D3D11_OPTIONS,&flags,sizeof(flags)));
        auto nativeLevel = use41?D3D10_FEATURE_LEVEL_10_1:D3D10_FEATURE_LEVEL_10_0;
        HRESULT h=D3D10CreateDevice1(nullptr,D3D10_DRIVER_TYPE_HARDWARE,nullptr,0,nativeLevel,D3D10_1_SDK_VERSION,&native);
        if(native)assert(native->GetFeatureLevel()==nativeLevel);
        std::printf("D3D11 FL10_%d hardware, CB offset=%d CB no-overwrite=%d SRV no-overwrite=%d, D3D10.1 FL10_%d HRESULT=%08lx\n",
            minor,flags.ConstantBufferOffsetting,flags.MapNoOverwriteOnDynamicConstantBuffer,flags.MapNoOverwriteOnDynamicBufferSRV,minor,h);
        ComPtr<ID3D11Buffer> data,constants;
        D3D11_BUFFER_DESC b{}; b.ByteWidth=64u<<20;b.Usage=D3D11_USAGE_DYNAMIC;
        b.BindFlags=D3D11_BIND_INDEX_BUFFER | D3D11_BIND_SHADER_RESOURCE;b.CPUAccessFlags=D3D11_CPU_ACCESS_WRITE;
        REQUIRE(dev->CreateBuffer(&b,nullptr,&data));
        D3D11_SHADER_RESOURCE_VIEW_DESC v{};v.Format=DXGI_FORMAT_R32_UINT;v.ViewDimension=D3D11_SRV_DIMENSION_BUFFER;
        v.Buffer.NumElements=b.ByteWidth/4;
        ComPtr<ID3D11ShaderResourceView> view;REQUIRE(dev->CreateShaderResourceView(data.Get(),&v,&view));
        b.ByteWidth=16u<<20;b.BindFlags=D3D11_BIND_CONSTANT_BUFFER;
        REQUIRE(dev->CreateBuffer(&b,nullptr,&constants));
        for(auto* ring:{data.Get(),constants.Get()})for(auto mode:{D3D11_MAP_WRITE_DISCARD,D3D11_MAP_WRITE_NO_OVERWRITE}){
            D3D11_MAPPED_SUBRESOURCE p{};
            REQUIRE(ctx->Map(ring,0,mode,0,&p));std::memset(static_cast<uint8_t*>(p.pData)+(mode==D3D11_MAP_WRITE_DISCARD?0:256),0,256);
            ctx->Unmap(ring,0);
        }
        UINT first=16,count=16;ctx->VSSetConstantBuffers1(0,1,constants.GetAddressOf(),&first,&count);
        ComPtr<ID3D11Buffer> gotbuf;UINT actual=0,n=0;
        ctx->VSGetConstantBuffers1(0,1,&gotbuf,&actual,&n);
        assert(gotbuf.Get()==constants.Get()&&actual==first&&n==count);
        ctx->ClearState();
        std::puts("PASS 64 MiB R32_UINT data SRV, 16 MiB CB, both mapping modes, range round-trip");
    }
};
struct Legacy {
    ComPtr<IDirect3D9> api;
    ComPtr<IDirect3DDevice9> dev;
    HWND hwnd=nullptr;
    void init() {
        api.Attach(Direct3DCreate9(D3D_SDK_VERSION));assert(api);
        D3DADAPTER_IDENTIFIER9 ad{};REQUIRE(api->GetAdapterIdentifier(0,0,&ad));
        hwnd=CreateWindowExW(0,L"STATIC",L"",WS_POPUP,0,0,32,32,nullptr,nullptr,GetModuleHandleW(nullptr),nullptr);
        assert(hwnd);
        D3DPRESENT_PARAMETERS pp{};pp.Windowed=TRUE;pp.SwapEffect=D3DSWAPEFFECT_DISCARD;pp.hDeviceWindow=hwnd;
        pp.BackBufferWidth=pp.BackBufferHeight=32;pp.BackBufferFormat=D3DFMT_X8R8G8B8;
        REQUIRE(api->CreateDevice(0,D3DDEVTYPE_HAL,hwnd,D3DCREATE_HARDWARE_VERTEXPROCESSING|D3DCREATE_FPU_PRESERVE,&pp,&dev));
        D3DCAPS9 caps{};REQUIRE(dev->GetDeviceCaps(&caps));
        std::printf("D3D9 HAL %s VS=%04lx PS=%04lx constants=%lu VS slots=%lu PS slots=%lu textures=%lu\n",ad.Description,
                    caps.VertexShaderVersion&65535,caps.PixelShaderVersion&65535,caps.MaxVertexShaderConst,
                    caps.MaxVertexShader30InstructionSlots,caps.MaxPixelShader30InstructionSlots,caps.MaxSimultaneousTextures);
    }
    ~Legacy(){dev.Reset();if(hwnd)DestroyWindow(hwnd);}
};
int main(int argc,char** argv){
    SetPriorityClass(GetCurrentProcess(),IDLE_PRIORITY_CLASS);
    std::setvbuf(stdout,nullptr,_IONBF,0);
    Legacy old;old.init();
    Modern devs[2];devs[0].init(false);devs[1].init(true);
    if(argc==1)return 0;
    for(int k=1;k<argc;++k){
        std::string mode=argv[k];int ok[2]{},made[2]{},native[2]{},all[2]{},rejected=0,retried=0;
        const bool sm3=mode.find("3_0")!=std::string::npos;
        const bool lowered=mode[0]=='s';
        const bool minor=mode.back()=='1';
        auto& current=devs[minor];
        std::string folder=(sm3&&lowered)?"sm3":"hlsl";
        fs::create_directories(mode);
        std::ofstream problems(mode+"/errors.txt"),report(mode+"/results.tsv");
        report<<"id\tstage\tbytes\tcompile_hr\tdevice_hr\tnative_hr\n";
        for(auto& f:fs::directory_iterator(folder)){
            if(f.path().extension()!=".hlsl")continue;
            const auto file=f.path().filename().string();const auto idx=std::stoi(file);const int px=file.find(".ps.")!=std::string::npos;
            std::ifstream input(f.path(),std::ios::binary);std::string src(std::istreambuf_iterator<char>(input),{});
            const auto profile=std::string(px?"ps_":"vs_")+mode.substr(mode.size()-3);
            ++all[px];
            unsigned samples = idx == 6 ? 4 : idx == 7 ? 8 : 2;
            if(lowered&&!sm3&&!gamma_legacy::sm4(src,!minor,samples)){problems<<file<<" conversion not supported\n";++rejected;continue;}
            ComPtr<ID3DBlob> code,msg;
            HRESULT hr=D3DCompile(src.data(),src.size(),file.c_str(),nullptr,nullptr,"main",profile.c_str(),sm3?D3DCOMPILE_OPTIMIZATION_LEVEL1:D3DCOMPILE_IEEE_STRICTNESS,0,&code,&msg);
            if (sm3 && FAILED(hr) && msg && std::strstr(static_cast<char*>(msg->GetBufferPointer()), "X4505")) {
                // FXC /O3 can fold the temporary expressions that overflow
                // r31 in complex pixel programs, without removing effects.
                ++retried; code.Reset(); msg.Reset();
                hr=D3DCompile(src.data(),src.size(),file.c_str(),nullptr,nullptr,"main",profile.c_str(),D3DCOMPILE_OPTIMIZATION_LEVEL3,0,&code,&msg);
            }
            HRESULT create=E_FAIL,second=E_FAIL;
            if(FAILED(hr)){
                problems<<file<<" "<<(msg?static_cast<char*>(msg->GetBufferPointer()):"no diagnostics")<<"\n";
            } else {
                ++ok[px];
                const auto bytes=code->GetBufferPointer();const auto len=code->GetBufferSize();
                std::ofstream out(mode+"/"+file+".cso",std::ios::binary);out.write(static_cast<char*>(bytes),len);
                if(sm3) {
                    ComPtr<IDirect3DVertexShader9> vs;ComPtr<IDirect3DPixelShader9> ps;
                    create=px?old.dev->CreatePixelShader(static_cast<DWORD*>(bytes),&ps):old.dev->CreateVertexShader(static_cast<DWORD*>(bytes),&vs);
                } else {
                    ComPtr<ID3D11VertexShader> vs;ComPtr<ID3D11PixelShader> ps;
                    create=px?current.dev->CreatePixelShader(bytes,len,nullptr,&ps):current.dev->CreateVertexShader(bytes,len,nullptr,&vs);
                    if(current.native){
                        ComPtr<ID3D10VertexShader> v;ComPtr<ID3D10PixelShader> p;
                        second=px?current.native->CreatePixelShader(bytes,len,&p):current.native->CreateVertexShader(bytes,len,&v);
                    }
                }
                made[px]+=SUCCEEDED(create);native[px]+=SUCCEEDED(second);
            }
            report<<idx<<'\t'<<px<<'\t'<<(code?code->GetBufferSize():0)<<'\t'<<std::hex<<hr<<'\t'<<create<<'\t'<<second<<std::dec<<'\n';
        }
        std::printf("%s compiled VS %d/%d PS %d/%d, device VS %d PS %d, native10 VS %d PS %d, unsupported %d, O3 retries %d\n",
                     mode.c_str(),ok[0],all[0],ok[1],all[1],made[0],made[1],native[0],native[1],rejected,retried);
    }
}
