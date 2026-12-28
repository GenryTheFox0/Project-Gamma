#include "gpu/compiler.h"
#include "core/log.h"
#include <array>
#include <cassert>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <vector>
namespace logx { void Write(Level,const char*,...) {} }
namespace gpu {
uint64_t Hash64(const void* data,size_t n,uint64_t seed){
    constexpr uint64_t kMul=0x9E3779B97F4A7C15ull;
    auto* p=static_cast<const uint8_t*>(data);
    uint64_t h=seed^(n*kMul);size_t i=0;
    for (;i+8<=n;i+=8){uint64_t v;std::memcpy(&v,p+i,8);h=(h^v)*kMul;h^=h>>29;}
    uint64_t tail=0;std::memcpy(&tail,p+i,n-i);h=(h^tail)*kMul;return h^(h>>32);
}
struct Variant {uint64_t hash; HlslKey hlsl; unsigned offset, words, pixel;std::array<uint8_t,sizeof(ShaderOptions)> opt;};
static constexpr Variant recipes[]={
#include "shader_list.inc"
#include "next/street_shaders.inc"
};
}
int main(int argc,char** argv){
 using namespace gpu;
 assert(argc==2);std::ifstream input(argv[1],std::ios::binary);
 std::vector<uint8_t> arc(std::istreambuf_iterator<char>(input),{});
 assert(arc.size()>4000000);
 std::filesystem::create_directories("hlsl");
 std::ofstream out("shaders.tsv");
 out<<"idx\tstage\tkey\tcheck\thash\twords\tfetches\ttextures\texports\tunknown\tmemexport\tanywhere\talpha\tvpos\n";
 unsigned n=0;
 for(auto& id:recipes){
  assert(id.offset+id.words*4<=arc.size());
  std::vector<uint32_t> code(id.words);
  for(unsigned j=0;j<id.words;++j){uint32_t x;std::memcpy(&x,arc.data()+id.offset+4*j,4);code[j]=__builtin_bswap32(x);}
  assert(Hash64(code.data(),id.words*4)==id.hash);
  ShaderOptions opt;
  static_assert(sizeof(opt)==84);
  std::memcpy(&opt,id.opt.data(),84);
  opt.sampler_heap=false;
  ShaderInfo info;
  auto source=TranslateShader(id.pixel?ShaderStage::Pixel:ShaderStage::Vertex,code.data(),code.size(),opt,info,ShaderTarget::Dxbc);
  const char *profile=id.pixel?"ps":"vs";
  std::ofstream shader("hlsl/"+std::to_string(n)+"."+profile+".hlsl",std::ios::binary);shader<<source;
  out<<n<<'\t'<<profile<<'\t'<<std::hex<<id.hlsl.key<<'\t'<<id.hlsl.check<<'\t'<<id.hash<<'\t'<<std::dec
     <<id.words<<'\t'<<info.fetches.size()<<'\t'<<info.textures.size()<<'\t'<<info.exports<<'\t'
     <<info.unknown<<'\t'<<info.memexport<<'\t'<<info.fetch_anywhere<<'\t'<<opt.alpha_test<<'\t'<<int(opt.vpos_reg)<<'\n';
  ++n;
 }
 std::printf("PASS archive identities and shader translation %u variants\n",n);
}
