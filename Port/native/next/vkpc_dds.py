"""Use the existing GammaDDS directory, pins, signatures and DXT contracts on Vulkan."""
def piece(t,a,b):
    s=t.index(a)
    return t[s:t.index(b,s+len(a))]
def implementation(here,source):
    skin=source(here/'ui/skins.h')
    validate=piece(skin,'    gamma_mods::Pin base(path.parent_path()','    mips=std::min(UINT(target.MipLevels)')
    catalog=piece(skin,'struct GammaSkins {','  template<class Cmd> void replace(')
    lookup=piece(skin,'    bool candidate=false;','    auto& a=match->second;').replace('return;','return nullptr;')
    return '''#include "mods.hpp"
namespace gamma_vkpc_dds {
struct GammaSkin {
  std::filesystem::path path;
  uint64_t key=0;
  UINT w=0,h=0,bc=0,mips=0;
  std::array<uint32_t,15> offsets{},pitches{},sizes{};
  std::vector<uint8_t> data;
  bool bad=false,logged=false;
  bool load(uint64_t& used){
    if(bad)return false;
    if(!data.empty())return true;
    bad=true;
'''+validate+'''    mips=std::max(1u,header[7]);
    if(mips>std::bit_width(std::max(w,h)))return false;
    uint64_t bytes=0;
    for(uint32_t level=0;level<mips;++level){
        offsets[level]=uint32_t(bytes);
        pitches[level]=((std::max(w>>level,1u)+3)/4)*(bc==18?8u:16u);
        sizes[level]=pitches[level]*((std::max(h>>level,1u)+3)/4);
        bytes+=sizes[level];
    }
    if(!bytes || bytes>33554432u || used+bytes>(192ull<<20) || bytes+128u>uint64_t(size.QuadPart))
        return false;
    std::vector<uint8_t> packed(static_cast<size_t>(bytes));
    if(!ReadFile(file.get(),packed.data(),DWORD(bytes),&got,nullptr)||got!=bytes)return false;
    data=std::move(packed);used+=bytes;bad=false;
    return true;
  }
};
'''+catalog+'''
  const GammaSkin* find(const uint8_t* src,size_t size,UINT w,UINT h,UINT fmt){
    if(!src||items.empty()||w<128||h<128||w>4096||h>4096||fmt<18||fmt>20)return nullptr;
'''+lookup+'''    auto& a=match->second;
    if(a.w!=w||a.h!=h||a.bc!=fmt||!a.load(used))return nullptr;
    if(!a.logged){
        a.logged=true;
        LOGR("PC Vulkan DDS: %016llx %ux%u mips=%u",hash,w,h,a.mips);
    }
    return &a;
  }
};
}
'''
def adapt(here,v,source,one):
    anchor='namespace gamma_output {'
    v=one(v,anchor,implementation(here,source)+anchor)
    v=one(v,'    std::unordered_map<uint64_t, Texture> gamma_images_;','''    std::unordered_map<uint64_t, Texture> gamma_images_;
    gamma_vkpc_dds::GammaSkins vkpc_skins_;''')
    anchor='    UploadTransition(tex.img, kCopyDest);'
    v=one(v,anchor,'''    const gamma_vkpc_dds::GammaSkin* skin=nullptr;
    if(!vkpc_skins_.items.empty() && !levels.empty() && !volume && !tex.cube && t.depth==1 &&
       t.dimension==xenos::Dimension::D2 && t.width==tex.img.w && t.height==tex.img.h){
        const auto& base=levels[0];
        const uint64_t span=uint64_t(base.pitch_blocks)*base.rows_blocks*xenos::Info(t.format).bytes;
        uint32_t fmt=tex.img.format==VK_FORMAT_BC1_RGBA_UNORM_BLOCK?18u:
                     tex.img.format==VK_FORMAT_BC2_UNORM_BLOCK?19u:
                     tex.img.format==VK_FORMAT_BC3_UNORM_BLOCK?20u:0u;
        if(fmt && fmt==uint32_t(t.format))
            skin=vkpc_skins_.find(Guest(base.address),span,t.width,t.height,fmt);
    }
'''+anchor)
    anchor='                xenos::LoadLevel(memory, t, levels[l], face, rows, pitch);'
    v=one(v,anchor,'''                if(skin && !face && l<skin->mips){
                    UploadLevel(tex.img,0,l,skin->data.data()+skin->offsets[l],skin->pitches[l],skin->sizes[l],1);
                    continue;
                }
'''+anchor)
    return v

