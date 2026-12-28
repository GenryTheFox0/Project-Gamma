"""Optional GammaDDS support for native D3D11 textures. Apply after dx11pc."""
def between(text,start,stop):
    at=text.index(start)
    return text[at:text.index(stop,at+len(start))]

def port(here,source):
    # Reuse the production loader's archive signatures, enabled mod order,
    # directory pins, format/size policy and header validation verbatim.
    src=source(here/'ui/skins.h')
    head=between(src,'#include "paths.h"','  std::array<D3D12_PLACED')
    verify=between(src,'    gamma_mods::Pin base(path.', '    mips=std::min')
    registry=between(src,'struct GammaSkins {','  template<class Cmd> void replace')
    lookup=between(src,'    if(!src||!target||w<128','    auto& a=match->second;')
    return head.replace('namespace gamma_pc {','namespace gamma_dx11_mods {')+'''
  std::vector<uint8_t> upload;
  std::array<UINT,15> offsets{}, pitches{};
  bool bad=false,logged=false;
  bool load(uint64_t& used){
    if(bad)return false;
    if(!upload.empty())return true;
    bad=true;
'''+verify+'''
    mips=std::max(1u,header[7]);
    size_t total=0;
    for(UINT level=0;level<mips;++level){
        const UINT x=std::max(1u,w>>level), y=std::max(1u,h>>level);
        offsets[level]=UINT(total);
        pitches[level]=((x+3)/4)*(bc==18?8:16);
        total+=size_t(pitches[level])*((y+3)/4);
    }
    if(!total || total>size_t(size.QuadPart)-128u || used+total>192ull*1024*1024)return false;
    std::vector<uint8_t> data(total);
    if(!ReadFile(file.get(),data.data(),DWORD(total),&got,nullptr)||got!=total)return false;
    upload=std::move(data);used+=total;bad=false;
    return true;
  }
};
'''+registry+'''
  void replace(const uint8_t* src,size_t size,UINT w,UINT h,UINT fmt,
               ID3D11DeviceContext* ctx,ID3D11Resource* target) {
'''+lookup+'''
    auto& a=match->second;
    if(a.w!=w||a.h!=h||a.bc!=fmt||!ctx)return;
    Microsoft::WRL::ComPtr<ID3D11Texture2D> texture;
    if(FAILED(target->QueryInterface(IID_PPV_ARGS(&texture))))return;
    D3D11_TEXTURE2D_DESC desc{};
    texture->GetDesc(&desc);
    UINT f=UINT(desc.Format);
    const UINT bc=(f>=70&&f<=72)?18:(f>=73&&f<=75)?19:(f>=76&&f<=78)?20:0;
    if(a.bc!=bc || desc.Width!=w || desc.Height!=h || desc.ArraySize!=1 ||
       desc.SampleDesc.Count!=1 || desc.Usage!=D3D11_USAGE_DEFAULT || !a.load(used))return;
    const UINT count=std::min(a.mips,desc.MipLevels);
    for(UINT level=0;level<count;++level)
        ctx->UpdateSubresource(texture.Get(),level,nullptr,a.upload.data()+a.offsets[level],a.pitches[level],0);
    if(!a.logged){LOGR("DX11 GammaDDS applied %016llx %ux%u mips=%u",hash,w,h,count);a.logged=true;}
  }
};
}
'''

def adapt(here,root,jobs,source,put,one):
    d=source(jobs['gpu/d3d11'])
    anchor='namespace gamma_output {'
    d=one(d,anchor,port(here,source)+'\n'+anchor)
    anchor='    std::unordered_map<uint64_t, Texture> gamma_images_;'
    d=one(d,anchor,anchor+'\n    gamma_dx11_mods::GammaSkins gamma_skins_;')
    marker='void D3D11Backend::UploadTexture(Texture& tex, const xenos::TextureFetch& t) {'
    i=d.index('\n}',d.index(marker))
    d=d[:i]+'''
    if(!gamma_skins_.items.empty() && !levels.empty() && t.dimension==xenos::Dimension::D2 && t.depth==1){
        const auto& l=levels.front();
        auto span=uint64_t(l.pitch_blocks)*l.rows_blocks*xenos::Info(t.format).bytes;
        gamma_skins_.replace(Guest(l.address),span,t.width,t.height,uint32_t(t.format),ctx_.Get(),tex.res.Get());
    }'''+d[i:]
    jobs['gpu/d3d11']=put('dx11pc_dds_renderer.cpp',d)
    print('PC D3D11: existing GammaDDS mod order and BC1/2/3 mips on the immediate context',flush=True)
