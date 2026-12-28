#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <d3d9.h>
#include <wrl/client.h>
#include <cassert>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <vector>
#include <array>
#include <set>
#include "legacy_pc9_texture.hpp"
#include "legacy_pc9_frame.hpp"

using Microsoft::WRL::ComPtr;
using gamma_pc9::V;
static void check(HRESULT hr,const char* expr) {
    if (FAILED(hr)) { std::fprintf(stderr,"FAIL %s HRESULT=%08lx\n",expr,hr); std::exit(2); }
}
#define REQUIRE(expr) check((expr),#expr)
namespace {
constexpr unsigned width=32, height=32, clear=0xffdb13eb;
using Pixels=std::array<uint32_t,width*height>;
struct Vertex{V attr[6];float id;};
struct Recipe {
    uint64_t hash;
    std::array<uint8_t,84> options;
    bool pixel,vertexBank;
    unsigned fetches;
    std::vector<uint8_t> slots;
    std::vector<D3DRESOURCETYPE> textures;
};
static const Recipe recipes[]={
#include "legacy_pc9_recipes.inc"
};
static const unsigned links[][2]={
#include "legacy_pc9_pairs.inc"
};
std::vector<DWORD> shader(const char* name) {
    std::ifstream input(name,std::ios::binary|std::ios::ate);assert(input);
    auto n=size_t(input.tellg());assert(n>4&&n%4==0);
    std::vector<DWORD> data(n/4);input.seekg(0);input.read((char*)data.data(),n);assert(input);
    return data;
}
std::array<Vertex,3> vertices() {
    // All six fetches of shader a72bba19f18f8656. Feed big-endian bytes
    // through the StreamFetch decoder used by the D3D9 material adapter.
    const V positions[]={{-1,-1,.5,1},{-1,3,.5,1},{3,-1,.5,1}};
    std::array<Vertex,3> result{};
    for(unsigned i=0;i<3;++i){
        V src[]={positions[i],{.30f,.45f,.85f,.55f},{.88f,.28f,.47f,1},
                 {float(i==2),float(i==1),.3f,.6f},{.4f,.1f,.2f,1},{.2f,.4f,.7f,1}};
        uint32_t be[24]{};
        for(unsigned j=0;j<6;++j)for(unsigned k=0;k<4;++k)
            be[4*j+k]=__builtin_bswap32(std::bit_cast<uint32_t>(src[j][k]));
        for(unsigned j=0;j<6;++j){
            gpu::StreamFetch s{(const uint8_t*)be,i*96,(i+1)*96,2,{j*16,96,38,0x688}};
            assert(gamma_pc9::decode(s,i,result[i].attr[j])&&result[i].attr[j]==src[j]);
            assert(!gamma_pc9::decode(s,i+1,result[i].attr[j]));
        }
        result[i].id=float(i);
    }
    return result;
}
struct Material {
    ComPtr<IDirect3D9> api;
    ComPtr<IDirect3DDevice9> dev;
    ComPtr<IDirect3DVertexShader9> vs;
    ComPtr<IDirect3DPixelShader9> ps;
    ComPtr<IDirect3DVertexDeclaration9> decl;
    ComPtr<IDirect3DSurface9> rt,readback;
    ComPtr<IDirect3DTexture9> tex[8];
    ComPtr<IDirect3DCubeTexture9> cube;
    std::vector<gamma_pc9::Program> programs;
    std::unique_ptr<gamma_pc9::Material> adapter;
    std::array<gamma_pc9::Texture,13> title;
    std::vector<uint8_t> mesh,meshIndices;
    float bounds[6]{};
    V vc[13]{},pc[49]{};
    HWND hwnd=nullptr;
    void init() {
        api.Attach(Direct3DCreate9(D3D_SDK_VERSION));assert(api);
        D3DADAPTER_IDENTIFIER9 ad{};REQUIRE(api->GetAdapterIdentifier(0,0,&ad));
        hwnd=CreateWindowExW(0,L"STATIC",L"",WS_POPUP,0,0,width,height,nullptr,nullptr,GetModuleHandleW(nullptr),nullptr);
        assert(hwnd);
        D3DPRESENT_PARAMETERS pp{};pp.Windowed=TRUE;pp.SwapEffect=D3DSWAPEFFECT_DISCARD;pp.hDeviceWindow=hwnd;
        pp.BackBufferWidth=width;pp.BackBufferHeight=height;pp.BackBufferFormat=D3DFMT_X8R8G8B8;
        REQUIRE(api->CreateDevice(0,D3DDEVTYPE_HAL,hwnd,D3DCREATE_HARDWARE_VERTEXPROCESSING|D3DCREATE_FPU_PRESERVE,&pp,&dev));
        std::printf("D3D9 hardware %s, 32x32 off-screen, Xbox VS a72bba19f18f8656 / PS a3608ff29f9dbb48\n",ad.Description);
        REQUIRE(dev->CreateRenderTarget(width,height,D3DFMT_A8R8G8B8,D3DMULTISAMPLE_NONE,0,FALSE,&rt,nullptr));
        REQUIRE(dev->CreateOffscreenPlainSurface(width,height,D3DFMT_A8R8G8B8,D3DPOOL_SYSTEMMEM,&readback,nullptr));
        REQUIRE(dev->SetRenderTarget(0,rt.Get()));
        REQUIRE(dev->SetRenderState(D3DRS_ZENABLE,FALSE));
        REQUIRE(dev->SetRenderState(D3DRS_CULLMODE,D3DCULL_NONE));
        REQUIRE(dev->SetRenderState(D3DRS_ALPHABLENDENABLE,FALSE));
        auto vertex=shader("sm3_0/13.vs.hlsl.cso"), pixel=shader("sm3_0/14.ps.hlsl.cso");
        assert(vertex[0]==D3DVS_VERSION(3,0)&&pixel[0]==D3DPS_VERSION(3,0));
        REQUIRE(dev->CreateVertexShader(vertex.data(),&vs));
        REQUIRE(dev->CreatePixelShader(pixel.data(),&ps));
        REQUIRE(dev->SetVertexShader(vs.Get()));REQUIRE(dev->SetPixelShader(ps.Get()));
        D3DVERTEXELEMENT9 layout[8]{};
        for(unsigned j=0;j<6;++j)layout[j]={0,WORD(j*16),D3DDECLTYPE_FLOAT4,D3DDECLMETHOD_DEFAULT,D3DDECLUSAGE_TEXCOORD,BYTE(j)};
        layout[6]={0,96,D3DDECLTYPE_FLOAT1,D3DDECLMETHOD_DEFAULT,D3DDECLUSAGE_TEXCOORD,9};
        layout[7]=D3DDECL_END();
        REQUIRE(dev->CreateVertexDeclaration(layout,&decl));
        REQUIRE(dev->SetVertexDeclaration(decl.Get()));
        vc[0]={.23f,.33f,.98f,1};
        for(unsigned i=0;i<4;++i)vc[1+i][i]=vc[5+i][i]=1;
        vc[9]={1,0,2,-1};vc[10]={1,1,1,1};vc[12]={0,0,1,0};
        REQUIRE(dev->SetVertexShaderConstantF(0,vc[0].data(),13));
        for(unsigned j=0;j<40;++j)pc[j]={.03f+.001f*j,.47f,.09f,.64f};
        pc[3]={.8f,.3f,.6f,1};pc[4]={.1f,.1f,.1f,1};
        pc[36]={.22f,.14f,0.f,.63f};pc[37]={1.f,1.f,2.f,8.f};
        pc[38]={.2f,.5f,.66f,.5f};pc[39]={1,0,2,-1};
        pc[40]={7,0,1,0};
        for(unsigned j=0;j<8;++j)pc[41+j]={4,4,0,0};
        REQUIRE(dev->SetPixelShaderConstantF(0,pc[0].data(),49));
        REQUIRE(dev->CreateCubeTexture(4,1,0,D3DFMT_A8R8G8B8,D3DPOOL_MANAGED,&cube,nullptr));
        for(unsigned i=0;i<8;++i){
            if(i!=6)REQUIRE(dev->CreateTexture(4,4,1,0,D3DFMT_A8R8G8B8,D3DPOOL_MANAGED,&tex[i],nullptr));
            REQUIRE(dev->SetTexture(i,i==6?static_cast<IDirect3DBaseTexture9*>(cube.Get()):tex[i].Get()));
            REQUIRE(dev->SetSamplerState(i,D3DSAMP_MINFILTER,D3DTEXF_LINEAR));
            REQUIRE(dev->SetSamplerState(i,D3DSAMP_MAGFILTER,D3DTEXF_LINEAR));
        }
        adapter=std::make_unique<gamma_pc9::Material>(dev.Get());
        for(const auto& r:recipes){
            auto path="sm3_0/"+std::to_string(programs.size())+(r.pixel?".ps":".vs")+".hlsl.cso";
            auto& pr=programs.emplace_back();
            pr.hash=r.hash;pr.pixel=r.pixel;pr.vertexBank=r.vertexBank;
            pr.fetches=r.fetches;pr.slots=r.slots;pr.textures=r.textures;
            static_assert(sizeof(pr.options)==84);
            std::memcpy(&pr.options,r.options.data(),84);
            REQUIRE(pr.create(dev.Get(),shader(path.c_str())));
        }
    }
    void loadTextures() {
        std::ifstream input("test-textures.bin",std::ios::binary);
        assert(input);
        for(unsigned i=0;i<title.size();++i) {
            unsigned bytes,words[6];
            input.read((char*)&bytes,4);input.read((char*)words,24);
            assert(input&&bytes<=0x200000);
            std::vector<uint8_t> data(bytes);
            input.read((char*)data.data(),bytes);
            assert(input);
            auto desc=xenos::DecodeTextureFetch(words);
            assert(FAILED(title[i].upload(dev.Get(),std::span(data).first(15),desc)));
            auto hr=title[i].upload(dev.Get(),data,desc);
            if(FAILED(hr))std::fprintf(stderr,"sample %u format %u size %ux%u dim %u mips %u/%u exp %d\n",
                i,unsigned(desc.format),desc.width,desc.height,unsigned(desc.dimension),desc.mip_min,desc.mip_max,desc.exp_adjust);
            REQUIRE(hr);
        }
        for(unsigned i=0;i<title.size();++i)assert(title[i].sample.gammaMask==(i>=10?7u:0u));
        std::puts("PASS 13 archived textures: BC1, BC3, R8, BGRA swizzle, cube maps, RGB gamma and truncated inputs");
        std::ifstream model("test-mesh.bin",std::ios::binary);
        unsigned count,num;
        model.read((char*)&count,4);model.read((char*)&num,4);
        assert(model&&count==1443&&num==817);
        mesh.resize(36*num);meshIndices.resize(count*2);
        model.read((char*)bounds,sizeof(bounds));
        model.read((char*)meshIndices.data(),meshIndices.size());
        model.read((char*)mesh.data(),mesh.size());
        assert(model);
    }
    HRESULT drawPair(unsigned vid,unsigned pid,bool indexed,unsigned negative=0,unsigned archive=0) {
        auto& vertex=programs[vid];auto& pixel=programs[pid];
        gpu::Shader v{},p{};
        v.hash=vertex.hash;p.hash=pixel.hash;
        gpu::State s{};s.vs=&v;s.ps=&p;s.link=vertex.options;s.link.vpos_reg=pixel.options.vpos_reg;
        s.regs[gpu::kRbColorControl-gpu::kRegFirst]=pixel.options.alpha_test?12:7;
        gpu::DrawConstants c{};c.ndc_scale[0]=c.ndc_scale[1]=c.ndc_scale[2]=c.ndc_scale[3]=1;
        c.vtx_fmt=4;c.alpha_func=7;c.vpos_scale=1;
        unsigned banks[512][4]{};
        auto constant=[&](unsigned addr,V value) {
            for(unsigned k=0;k<4;++k)banks[addr][k]=__builtin_bswap32(std::bit_cast<unsigned>(value[k]));
        };
        for(unsigned j=0;j<256;++j){
            V unit{};unit[(j+3)%4]=1;constant(j,unit);
            constant(256+j,{.2f,.4f,.6f,1});
        }
        for(unsigned j=0;j<10;++j)constant(programs[13].slots[j],vc[j]);
        for(unsigned j=0;j<40;++j)constant(256+programs[14].slots[j],pc[j]);
        s.consts=(const uint8_t*)banks;
        auto data=vertices();
        unsigned raw[3][9][4]{};
        for(unsigned i=0;i<3;++i)for(unsigned j=0;j<6;++j)for(unsigned k=0;k<4;++k)
            raw[i][j][k]=__builtin_bswap32(std::bit_cast<unsigned>(data[i].attr[j][k]));
        gpu::StreamFetch streams[9]{};
        for(unsigned j=0;j<9;++j)streams[j]={(const uint8_t*)raw,0,sizeof(raw),2,{j*16,sizeof(raw[0]),38,0x688}};
        gpu::DrawArgs args{};args.count=3;args.streams=streams;
        uint16_t ids[3]={0,0x100,0x200};
        if(indexed){args.indices=(const uint8_t*)ids;args.index_endian=1;}
        if(archive==5 || archive==6){
            // Genuine positions and indices from a 36-byte city stream.
            // Other attributes use test values. The test orthographic
            // projection and material are not the authored building pass.
            args.count=UINT(meshIndices.size()/2);args.indices=meshIndices.data();args.index_endian=1;
            streams[0]={mesh.data(),0,uint32_t(mesh.size()),2,{0,36,57,0x688}};
            for(unsigned k=1;k<6;++k)streams[k].fetch.stride=0;
            const float size=archive==5?1.7f:.85f;
            for(unsigned k=0;k<2;++k){
                float lo=bounds[2*k],hi=bounds[2*k+1];
                c.ndc_scale[k]=size/(hi-lo);
                c.ndc_offset[k]=-(hi+lo)*.5f*c.ndc_scale[k];
            }
            c.ndc_scale[2]=0;c.ndc_offset[2]=.5f;
        }
        std::vector<gamma_pc9::Sample> resources;
        for(unsigned j=0;j<pixel.textures.size();++j){
            auto* view = pixel.textures[j]==D3DRTYPE_CUBETEXTURE
                   ?static_cast<IDirect3DBaseTexture9*>(cube.Get())
                   :static_cast<IDirect3DBaseTexture9*>(tex[j==6?5:j].Get());
            resources.push_back({view,4,4});
            if(archive)resources.back()=title[archive==2&&j==0?8:archive==2&&j==6?9:j].sample;
            if(archive>=3) {
                if(j==0)resources.back()=title[10].sample;
                if(j==3)resources.back()=title[11].sample;
                if(j==6)resources.back()=title[12].sample;
                if(archive==4)resources.back().gammaMask=0;
            }
        }
        if(negative==1)streams[0].size=15;
        if(negative==2)p.hash=1;
        if(negative==3)c.clip[0][0]=1;
        if(negative==4)resources.front().swizzle=0x680;
        if(negative==5)args.base_vertex=-1;
        return adapter->draw(s,args,c,vertex,pixel,resources);
    }
    Pixels render(unsigned seed,unsigned route=0) {
        for(unsigned i=0;i<8;++i)for(unsigned face=0;face<(i==6?6u:1u);++face){
            D3DLOCKED_RECT lock{};
            if(i==6)REQUIRE(cube->LockRect(D3DCUBEMAP_FACES(face),0,&lock,nullptr,0));
            else REQUIRE(tex[i]->LockRect(0,&lock,nullptr,0));
            for(unsigned y=0;y<4;++y)for(unsigned x=0;x<4;++x){
                auto* row=(uint32_t*)((char*)lock.pBits+lock.Pitch*y);
                row[x]=0x90000000 | ((37+13*i+seed*100+face*5)<<16) | ((33+20*x+seed*30)<<8) | (21+y*23+seed*96);
            }
            if(i==6)REQUIRE(cube->UnlockRect(D3DCUBEMAP_FACES(face),0));else REQUIRE(tex[i]->UnlockRect(0));
        }
        auto data=vertices();
        REQUIRE(dev->Clear(0,nullptr,D3DCLEAR_TARGET,clear,1,0));
        REQUIRE(dev->BeginScene());
        if(route) REQUIRE(drawPair(13,14,route>=2,0,route==5?seed+5:route==4?seed+3:route==3?seed+1:0));
        else REQUIRE(dev->DrawPrimitiveUP(D3DPT_TRIANGLELIST,1,data.data(),sizeof(Vertex)));
        REQUIRE(dev->EndScene());
        REQUIRE(dev->GetRenderTargetData(rt.Get(),readback.Get()));
        D3DLOCKED_RECT lock{};REQUIRE(readback->LockRect(&lock,nullptr,D3DLOCK_READONLY));
        Pixels p{};
        for(unsigned y=0;y<height;++y)std::memcpy(&p[width*y],(char*)lock.pBits+lock.Pitch*y,width*4);
        REQUIRE(readback->UnlockRect());
        std::set<uint32_t> colors(p.begin(),p.end());
        std::printf("draw %u changed=%zu colors=%zu center=%08x\n",seed,
                    std::count_if(p.begin(),p.end(),[](auto v){return v!=clear;}),colors.size(),p[p.size()/2+width/2]);
        return p;
    }
    Pixels download(IDirect3DSurface9* source){
        REQUIRE(dev->GetRenderTargetData(source,readback.Get()));
        D3DLOCKED_RECT lock{};
        REQUIRE(readback->LockRect(&lock,nullptr,D3DLOCK_READONLY));
        Pixels p{};
        for(unsigned y=0;y<height;++y)std::memcpy(&p[width*y],(char*)lock.pBits+lock.Pitch*y,width*4);
        REQUIRE(readback->UnlockRect());
        return p;
    }
    void testFrame(const Pixels& expected){
        gamma_pc9::Frame frame(dev.Get());
        REQUIRE(frame.init(width,height));
        float color[]={219.f/255.f,19.f/255.f,235.f/255.f,1.f};
        REQUIRE(frame.clear(1|gpu::kClearZ|gpu::kClearStencil,color,1,0,nullptr));
        REQUIRE(dev->BeginScene());
        REQUIRE(frame.query(true));
        REQUIRE(drawPair(13,14,true,0,5));
        REQUIRE(frame.query(false));
        REQUIRE(dev->EndScene());
        REQUIRE(frame.flush());
        unsigned samples=0;
        if(frame.samples(samples)!=S_OK||samples==0)std::abort();
        assert(download(frame.color())==expected);
        gpu::ResolveArgs dst{};dst.rect={0,0,width,height};dst.dst_base=0x10000;
        dst.dst_pitch=width;dst.dst_height=height;
        REQUIRE(frame.resolve(dst));
        REQUIRE(frame.copy(dst.dst_base,0x20000,dst.rect,dst.rect));
        for(auto key:{0x10000u,0x20000u}) {
            ComPtr<IDirect3DSurface9> plane;
            REQUIRE(frame.image(key)->GetSurfaceLevel(0,&plane));
            assert(download(plane.Get())==expected);
        }
        REQUIRE(frame.present(0x20000));
        dst.rect={3,4,12,16};dst.dst_x=3;dst.dst_y=4;dst.clear=1;
        REQUIRE(frame.resolve(dst));
        auto partial=download(frame.color());
        for(unsigned y=0;y<height;++y)for(unsigned x=0;x<width;++x){
            auto k=y*width+x;
            assert(partial[k]==((x>=3&&x<12&&y>=4&&y<16)?0u:expected[k]));
        }
        dst.source=4;
        assert(frame.resolve(dst)==D3DERR_NOTAVAILABLE);
        std::printf("PASS D3D9 RGBA8 resolve, copy, partial clear, occlusion %u, event, hidden swap-chain present\n",samples);
        REQUIRE(dev->SetDepthStencilSurface(nullptr));REQUIRE(dev->SetRenderTarget(0,rt.Get()));
    }
    ~Material(){if(hwnd)DestroyWindow(hwnd);}
};
}
int main() {
    SetPriorityClass(GetCurrentProcess(),IDLE_PRIORITY_CLASS);
    std::setvbuf(stdout,nullptr,_IONBF,0);
    Material draw;draw.init();
    auto a=draw.render(0),b=draw.render(1),c=draw.render(0);
    unsigned changed=0;
    for(unsigned i=0;i<a.size();++i)changed+=bool((a[i]^b[i])&0xffffff);
    std::printf("RGB changed %u, repeat identical %d\n",changed,int(a==c));
    if(a!=c||changed<512||std::count(a.begin(),a.end(),clear)>32)return 3;
    std::puts("PASS D3D9 material: six vertex attributes, seven 2D textures and a cubemap, GPU readback");
    auto indirect=draw.render(0,1),indexed=draw.render(1,2);
    assert(indirect==a&&indexed==b);
    draw.loadTextures();
    auto ta=draw.render(0,3),tb=draw.render(1,3),tc=draw.render(0,3);
    unsigned delta=0;
    for(unsigned i=0;i<ta.size();++i)delta+=bool((ta[i]^tb[i])&0xffffff);
    std::printf("Archive A/B/A: RGB changed %u, repeat identical %d\n",delta,int(ta==tc));
    if(delta==0||ta!=tc)return 4;
    auto ga=draw.render(0,4),gb=draw.render(1,4),gc=draw.render(0,4);
    delta=0;
    for(unsigned i=0;i<ga.size();++i)delta+=bool((ga[i]^gb[i])&0xffffff);
    std::printf("Post-filter gamma on/off/on: RGB changed %u, repeat identical %d\n",delta,int(ga==gc));
    if(delta==0||ga!=gc)return 5;
    auto ma=draw.render(0,5),mb=draw.render(1,5),mc=draw.render(0,5);
    auto count=[](const Pixels& p){return p.size()-std::count(p.begin(),p.end(),clear);};
    std::printf("Archive positions: 817 vertices, 1443 indices, coverage %zu -> %zu -> %zu\n",count(ma),count(mb),count(mc));
    if(ma!=mc||count(mb)<8||count(ma)<=count(mb))return 6;
    draw.testFrame(ma);
    REQUIRE(draw.dev->BeginScene());
    for(unsigned n=1;n<=5;++n)assert(FAILED(draw.drawPair(13,14,true,n)));
    unsigned bank=0;
    for(const auto& pair:links){
        REQUIRE(draw.drawPair(pair[0],pair[1],true));
        bank+=draw.programs[pair[0]].vertexBank;
    }
    REQUIRE(draw.dev->EndScene());
    REQUIRE(draw.dev->GetRenderTargetData(draw.rt.Get(),draw.readback.Get()));
    std::printf("PASS gpu::State and DrawArgs 16-bit indices and direct match reference, five negative cases, %zu pairs submitted (%u VTF)\n",std::size(links),bank);
}
