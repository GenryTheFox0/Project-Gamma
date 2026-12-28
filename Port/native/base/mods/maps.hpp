// GAMMA asset mods. Textures can arrive via either the standalone archive
// or a DEFLATE-compressed dataset. Replace inside the normal D3D12 copy pass.
#pragma once
#include "mods.hpp"
#include <map>
#include <array>
namespace rex::graphics::d3d12 {
struct GammaSkin {
  std::filesystem::path path;
  uint64_t key=0;
  UINT w=0,h=0,bc=0,mips=0;
  std::array<D3D12_PLACED_SUBRESOURCE_FOOTPRINT,15> layout{};
  Microsoft::WRL::ComPtr<ID3D12Resource> upload;
  bool bad=false,logged=false;
  bool load(ID3D12Device* device,const D3D12_RESOURCE_DESC& target,uint64_t& used){
    if(bad)return false;
    if(upload)return true;
    bad=true;
    gamma_mods::Pin base(path.parent_path().parent_path().parent_path().parent_path(),true);
    if(!base)return false;
    gamma_mods::Pin one(path.parent_path().parent_path().parent_path(),true);if(!one)return false;
    gamma_mods::Pin game(path.parent_path().parent_path(),true);if(!game)return false;
    gamma_mods::Pin dir(path.parent_path(),true);if(!dir)return false;
    gamma_mods::Pin file(path,false);if(!file)return false;
    LARGE_INTEGER size{};DWORD got=0;
    uint32_t header[32]{};
    if(!GetFileSizeEx(file.get(),&size)||size.QuadPart<136||size.QuadPart>33554432||
       !ReadFile(file.get(),header,128,&got,nullptr)||got!=128||header[0]!=0x20534444||
       header[1]!=124||header[3]!=h||header[4]!=w||header[19]!=32||header[21]!=(bc==18?0x31545844u:bc==19?0x33545844u:0x35545844u)||
       header[7]>14||header[28])return false;
    mips=std::min(UINT(target.MipLevels),std::max(1u,header[7]));
    UINT rows[15]{};UINT64 bytes[15]{},total=0;
    device->GetCopyableFootprints(&target,0,mips,0,layout.data(),rows,bytes,&total);
    if(total==0||total>33554432||used+total>192ull*1024*1024)return false;
    D3D12_HEAP_PROPERTIES heap{};heap.Type=D3D12_HEAP_TYPE_UPLOAD;heap.CreationNodeMask=heap.VisibleNodeMask=1;
    D3D12_RESOURCE_DESC buf{};buf.Dimension=D3D12_RESOURCE_DIMENSION_BUFFER;
    buf.Width=total;buf.Height=1;buf.DepthOrArraySize=1;buf.MipLevels=1;buf.SampleDesc.Count=1;
    buf.Layout=D3D12_TEXTURE_LAYOUT_ROW_MAJOR;
    Microsoft::WRL::ComPtr<ID3D12Resource> stage;
    if(FAILED(device->CreateCommittedResource(&heap,D3D12_HEAP_FLAG_NONE,&buf,D3D12_RESOURCE_STATE_GENERIC_READ,
       nullptr,IID_PPV_ARGS(stage.GetAddressOf()))))return false;
    std::vector<uint8_t> data(size_t(size.QuadPart)-128u);
    if(!ReadFile(file.get(),data.data(),DWORD(data.size()),&got,nullptr)||got!=data.size())return false;
    void* ptr=nullptr;D3D12_RANGE empty{0,0};size_t p=0;
    if(FAILED(stage->Map(0,&empty,&ptr)))return false;
    for(UINT level=0;level<mips;level++){
       if(rows[level]*bytes[level]+p>data.size()){stage->Unmap(0,nullptr);return false;}
       for(UINT y=0;y<rows[level];y++){
         memcpy(static_cast<unsigned char*>(ptr)+layout[level].Offset+y*layout[level].Footprint.RowPitch,
            data.data()+p,size_t(bytes[level]));p+=size_t(bytes[level]);
       }
    }
    stage->Unmap(0,nullptr);
    upload=std::move(stage);used+=total;bad=false;
    return true;
  }
};
struct GammaSkins {
  std::map<uint64_t,GammaSkin> items;
  uint64_t used=0;
  GammaSkins() {
    namespace fs=std::filesystem;
    auto* cfg=_wgetenv(L"GAMMA_PROFILE");if(!cfg||!*cfg)return;
    const auto home=fs::path(cfg).parent_path().parent_path();
    gamma_mods::Pin root(home/L"Mods",true);if(!root)return;
    for(auto& id:gamma_mods::enabled(home)){
      const auto mod=home/L"Mods"/id;
      gamma_mods::Pin parent(mod,true);if(!parent)continue;
      gamma_mods::Pin game(mod/L"game",true);if(!game)continue;
      const auto dir=mod/L"game/GammaDDS";
      gamma_mods::Pin sub(dir,true);if(!sub)continue;
      std::error_code ec;
      for(fs::directory_iterator it(dir,ec),end;!ec&&it!=end&&items.size()<2048;it.increment(ec)){
        const auto& file=it->path();auto stem=file.stem().wstring();
        if(file.extension()!=L".dds"||stem.size()!=16||stem.find_first_not_of(L"0123456789abcdefABCDEF")!=std::wstring::npos)continue;
        gamma_mods::Pin pin(file,false);if(!pin)continue;
        DWORD got;uint32_t h[32]{};
        if(!ReadFile(pin.get(),h,sizeof(h),&got,nullptr)||got!=sizeof(h)||h[0]!=0x20534444)continue;
        const UINT bc=h[21]==0x31545844?18:h[21]==0x33545844?19:h[21]==0x35545844?20:0;
        if(!bc||h[4]<128||h[3]<128||h[4]>4096||h[3]>4096)continue;
        uint64_t sig=wcstoull(stem.c_str(),nullptr,16);
        auto& skin=items[sig];skin.key=sig;skin.path=file;skin.w=h[4];skin.h=h[3];skin.bc=bc;
      }
    }
    if(!items.empty())REXGPU_INFO("GAMMA DDS indexed {} override(s)",items.size());
  }
  template<class Cmd> void replace(const uint8_t* src,size_t size,UINT w,UINT h,UINT fmt,
        UINT lo,UINT hi,ID3D12Device* device,ID3D12Resource* target,Cmd& cmd){
    if(!src||!target||w<128||h<128||w>4096||h>4096||fmt<18||fmt>20)return;
    bool candidate=false;
    for(const auto& [sig,a]:items)if(a.w==w&&a.h==h&&a.bc==fmt){candidate=true;break;}
    if(!candidate)return;
    const auto mid=(w*h/(fmt==18?4u:2u))&~4095u;
    if(size<mid+4096u)return;
    uint64_t hash=14695981039346656037ull;
    for(unsigned a:{0u,mid})for(unsigned i=a;i<a+4096;i++)hash=(hash^src[i])*1099511628211ull;
    auto match=items.find(hash);if(match==items.end())return;
    auto& a=match->second;auto desc=target->GetDesc();
    const auto f=desc.Format;
    UINT bc=(f>=70&&f<=72)?18:(f>=73&&f<=75)?19:(f>=76&&f<=78)?20:0;
    if(a.w!=w||a.h!=h||a.bc!=fmt||a.bc!=bc||desc.Width!=w||desc.Height!=h||desc.DepthOrArraySize!=1||
       desc.Dimension!=D3D12_RESOURCE_DIMENSION_TEXTURE2D||!a.load(device,desc,used))return;
    if(!a.logged){REXGPU_INFO("GAMMA DDS applied {:016X} {}x{} mips={}",hash,w,h,a.mips);a.logged=true;}
    D3D12_TEXTURE_COPY_LOCATION dst{},source{};
    dst.pResource=target;dst.Type=D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX;
    source.pResource=a.upload.Get();source.Type=D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT;
    for(UINT level=lo;level<=hi&&level<a.mips&&level<desc.MipLevels;level++){
       source.PlacedFootprint=a.layout[level];dst.SubresourceIndex=level;
       cmd.D3DCopyTextureRegion(&dst,0,0,0,&source,nullptr);
    }
  }
};
inline GammaSkins& GammaDDS(){static GammaSkins skins;return skins;}
}
