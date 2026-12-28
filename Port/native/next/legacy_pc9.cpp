#define NOMINMAX
#define WIN32_LEAN_AND_MEAN
#include "legacy_pc9.hpp"
#include <unordered_map>

namespace gamma_pc9 {
#define PC9_REQUIRE(expr) do { HRESULT _hr_ = (expr); if (FAILED(_hr_)) return _hr_; } while (false)
HRESULT Program::create(IDirect3DDevice9* dev, std::span<const DWORD> words) {
    if(!dev || words.size()<2 || words.front()!=(pixel?D3DPS_VERSION(3,0):D3DVS_VERSION(3,0)) ||
       words.back()!=0xffffu || vs || ps || decl || options.motion || options.sampler_heap)
        return D3DERR_INVALIDCALL;
    if(pixel){
        if(!fetches && !vertexBank && textures.size()<=16 && slots.size()+1+2*textures.size()<=224)
            return dev->CreatePixelShader(words.data(), &ps);
        return D3DERR_INVALIDCALL;
    }
    if(fetches>9 || !textures.empty() || slots.size()+3>256) return D3DERR_INVALIDCALL;
    D3DVERTEXELEMENT9 elements[11]{};
    for(unsigned i=0;i<fetches;++i)
        elements[i]={0,WORD(i*16),D3DDECLTYPE_FLOAT4,D3DDECLMETHOD_DEFAULT,D3DDECLUSAGE_TEXCOORD,BYTE(i)};
    elements[fetches]={0,WORD(fetches*16),D3DDECLTYPE_FLOAT1,D3DDECLMETHOD_DEFAULT,D3DDECLUSAGE_TEXCOORD,9};
    elements[fetches+1]=D3DDECL_END();
    ComPtr<IDirect3DVertexDeclaration9> input;
    PC9_REQUIRE(dev->CreateVertexDeclaration(elements,&input));
    PC9_REQUIRE(dev->CreateVertexShader(words.data(), &vs));
    decl=std::move(input);
    return S_OK;
}

bool PreparedDraw::prepare(const gpu::DrawArgs& a,unsigned fetches) {
    using namespace gpu;
    if ((fetches&&!a.streams)||!a.count||a.count>(1u<<22)||fetches>9||a.index_endian>3)
        return false;
    indices.clear();bytes.clear();
    stride=fetches*16+4;
    std::unordered_map<uint32_t,uint32_t> seen;
    auto push = [&](uint32_t index) {
        auto [it,add]=seen.try_emplace(index,uint32_t(seen.size()));
        if(add){
            int64_t actual=int64_t(index)+a.base_vertex;
            if(actual<0 || actual>0xffffff) return false; // exact FP32 vertex ID
            for(unsigned k=0;k<fetches;++k){
                V lane{};
                if(!decode(a.streams[k],uint32_t(actual),lane))return false;
                bytes.insert(bytes.end(),lane.begin(),lane.end());
            }
            bytes.push_back(float(actual));
        }
        indices.push_back(it->second);
        return true;
    };
    for(unsigned j=0;j<a.count;++j){
        uint32_t index=0;
        if(!a.indices){
            if(j>UINT32_MAX-a.start)return false;
            index=a.start+j;
        }else if(a.index32){
            std::memcpy(&index,a.indices+4*j,4);
            index=swap(index,a.index_endian);
        }else{
            uint16_t n;std::memcpy(&n,a.indices+2*j,2);
            index=a.index_endian==1?__builtin_bswap16(n):n;
        }
        if(!push(index))return false;
    }
    switch(a.prim){
    case kPrimTriangleList:
        topology=D3DPT_TRIANGLELIST;primitives=a.count/3;return a.count%3==0;
    case kPrimTriangleFan:case kPrimTriangleStrip:
        if(a.count<3)return false;
        topology=a.prim==kPrimTriangleFan?D3DPT_TRIANGLEFAN:D3DPT_TRIANGLESTRIP;
        primitives=a.count-2;return true;
    case kPrimPointList:
        // D3D9 does not accept indexed points. Keep distinct repeated vertices.
        if(a.indices)return false;
        topology=D3DPT_POINTLIST;primitives=a.count;return true;
    case kPrimLineList:
        topology=D3DPT_LINELIST;primitives=a.count/2;return a.count%2==0;
    case kPrimLineLoop:case kPrimLineStrip:
        if(a.count<2)return false;
        if(a.prim==kPrimLineLoop)indices.push_back(indices.front());
        topology=D3DPT_LINESTRIP;primitives=UINT(indices.size()-1);return true;
    case kPrimQuadList:
        if(a.count%4)return false;
        indices.resize(a.count/4*6);
        for(unsigned n=a.count/4;n-->0;){
            auto a0=indices[4*n],a1=indices[4*n+1],a2=indices[4*n+2],a3=indices[4*n+3];
            uint32_t pair[]={a0,a1,a2,a0,a2,a3};
            std::copy_n(pair,6,indices.begin()+6*n);
        }
        primitives=a.count/2;topology=D3DPT_TRIANGLELIST;return true;
    default:return false;
    }
}
static V read4(const uint8_t* src) {
    V v{};
    for(unsigned i=0;i<4;++i){
        uint32_t raw;std::memcpy(&raw,src+4*i,4);
        v[i]=std::bit_cast<float>(__builtin_bswap32(raw));
    }
    return v;
}

HRESULT Material::uploadBank(const uint8_t* be) {
    if(!bank_)
        PC9_REQUIRE(dev_->CreateTexture(256,1,1,0,D3DFMT_A32B32G32R32F,D3DPOOL_MANAGED,&bank_,nullptr));
    D3DLOCKED_RECT map{};
    PC9_REQUIRE(bank_->LockRect(0,&map,nullptr,0));
    if(!map.pBits||map.Pitch<4096){bank_->UnlockRect(0);return E_FAIL;}
    for(unsigned i=0;i<256;++i){
        auto v=read4(be+16*i);
        std::memcpy(static_cast<uint8_t*>(map.pBits)+16*i,v.data(),16);
    }
    PC9_REQUIRE(bank_->UnlockRect(0));
    constexpr DWORD slot=D3DVERTEXTEXTURESAMPLER0;
    PC9_REQUIRE(dev_->SetTexture(slot,bank_.Get()));
    PC9_REQUIRE(dev_->SetSamplerState(slot,D3DSAMP_MINFILTER,D3DTEXF_POINT));
    PC9_REQUIRE(dev_->SetSamplerState(slot,D3DSAMP_MAGFILTER,D3DTEXF_POINT));
    PC9_REQUIRE(dev_->SetSamplerState(slot,D3DSAMP_MIPFILTER,D3DTEXF_NONE));
    PC9_REQUIRE(dev_->SetSamplerState(slot,D3DSAMP_ADDRESSU,D3DTADDRESS_CLAMP));
    PC9_REQUIRE(dev_->SetSamplerState(slot,D3DSAMP_ADDRESSV,D3DTADDRESS_CLAMP));
    return S_OK;
}

HRESULT Material::draw(const gpu::State& state,const gpu::DrawArgs& a,const gpu::DrawConstants& d,
                       const Program& vs,const Program& ps,std::span<const Sample> textures) {
    if(!dev_||!state.vs||!state.ps||!state.consts||!vs.vs||!ps.ps||!vs.decl||
       state.vs->hash!=vs.hash||state.ps->hash!=ps.hash||textures.size()!=ps.textures.size()||
       ps.options.vpos_reg!=state.link.vpos_reg||
       std::memcmp(vs.options.export_map,state.link.export_map,16)!=0)return D3DERR_INVALIDCALL;
    unsigned ctrl=state.Reg(gpu::kRbColorControl);
    bool alpha=((ctrl&8)!=0)&&((ctrl&7)!=7);
    if(alpha!=ps.options.alpha_test)return D3DERR_INVALIDCALL;
    for(auto& plane:d.clip)for(float x:plane)if(x!=0)return D3DERR_NOTAVAILABLE;
    for(unsigned i=0;i<textures.size();++i){
        const auto& t=textures[i];
        if(!t.view||t.view->GetType()!=ps.textures[i]||!t.width||!t.height||t.swizzle!=0x688||t.gammaMask>15)
            return D3DERR_NOTAVAILABLE;
    }
    if(!draw_.prepare(a,vs.fetches))return D3DERR_INVALIDCALL;
    std::array<V,256> vc{};
    unsigned at=0;
    for(auto index:vs.slots)vc[at++]=read4(state.consts+16*index);
    std::memcpy(vc[at++].data(),d.ndc_scale,16);
    std::memcpy(vc[at++].data(),d.ndc_offset,16);
    vc[at++]={float(d.vtx_fmt&1),float((d.vtx_fmt>>1)&1),float((d.vtx_fmt>>2)&1),0};
    PC9_REQUIRE(dev_->SetVertexShaderConstantF(0,vc[0].data(),at));
    if(vs.vertexBank)PC9_REQUIRE(uploadBank(state.consts));
    else PC9_REQUIRE(dev_->SetTexture(D3DVERTEXTEXTURESAMPLER0,nullptr));
    std::array<V,224> pc{};
    at=0;
    for(auto index:ps.slots)pc[at++]=read4(state.consts+4096+16*index);
    pc[at++]={float(d.alpha_func),d.alpha_ref,d.vpos_scale,d.input_shift};
    for(unsigned i=0;i<textures.size();++i){
        const auto& t=textures[i];
        const float h=((d.resolved_ps>>i)&1)?d.resolve_shift:0;
        pc[at++]={float(t.width),float(t.height),h,float((d.point_ps>>i)&1)};
        PC9_REQUIRE(dev_->SetTexture(i,t.view));
        PC9_REQUIRE(dev_->SetSamplerState(i,D3DSAMP_MINFILTER,t.min));
        PC9_REQUIRE(dev_->SetSamplerState(i,D3DSAMP_MAGFILTER,t.mag));
        PC9_REQUIRE(dev_->SetSamplerState(i,D3DSAMP_MIPFILTER,t.mip));
        PC9_REQUIRE(dev_->SetSamplerState(i,D3DSAMP_ADDRESSU,t.u));
        PC9_REQUIRE(dev_->SetSamplerState(i,D3DSAMP_ADDRESSV,t.v));
        PC9_REQUIRE(dev_->SetSamplerState(i,D3DSAMP_ADDRESSW,t.w));
        PC9_REQUIRE(dev_->SetSamplerState(i,D3DSAMP_SRGBTEXTURE,FALSE));
    }
    for (const auto& t:textures) {
        for (unsigned j=0;j<4;++j) pc[at][j]=float((t.gammaMask>>j)&1);
        ++at;
    }
    PC9_REQUIRE(dev_->SetPixelShaderConstantF(0,pc[0].data(),at));
    PC9_REQUIRE(dev_->SetVertexShader(vs.vs.Get()));
    PC9_REQUIRE(dev_->SetPixelShader(ps.ps.Get()));
    PC9_REQUIRE(dev_->SetVertexDeclaration(vs.decl.Get()));
    if(!a.indices&&a.prim!=gpu::kPrimQuadList&&a.prim!=gpu::kPrimLineLoop)
        return dev_->DrawPrimitiveUP(draw_.topology,draw_.primitives,draw_.bytes.data(),draw_.stride);
    UINT num=UINT(draw_.bytes.size()*sizeof(float)/draw_.stride);
    return dev_->DrawIndexedPrimitiveUP(draw_.topology,0,num,draw_.primitives,
                        draw_.indices.data(),D3DFMT_INDEX32,draw_.bytes.data(),draw_.stride);
}
#undef PC9_REQUIRE
}
