#include "paths.h"
#include "pc_host.h"
#include <xmmintrin.h>
#include "core/log.h"
#include "mouse.hpp"
// Gamma | local PC UI for USA 534507F1. Uses the original EoR text setter.
#include <windows.h>
#include "cpu/ppc_context.h"
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <string_view>
#include <unordered_map>
#include <vector>
#include <algorithm>
#include <array>
#include <optional>
#include <atomic>
#include <unordered_set>
#include <fstream>
#include <utility>
#include "eor_original_widget_api.h"
#include "eor_original_pc_page_view.h"
static std::atomic<ULONGLONG> titleTime{0};
static std::atomic<ULONGLONG> readyTime{0},settingsTime{0};
static std::atomic<bool> inFrontend=false;
extern "C" double title_seconds(){
 if(settingsTime)return 16.56+double(GetTickCount64()-settingsTime)*.001;
 if(readyTime)return 12.6+double(GetTickCount64()-readyTime)*.001;
 auto stamp=titleTime.load();
 if(!stamp)return -1.;
 if(inFrontend)return 12.5;
 return double((GetTickCount64()-stamp)%6500)*.001;
}
namespace gu {
using namespace hulk::eor::ui;
extern "C" int GammaUseKeys();
static std::atomic<bool> onTitle=false;
static thread_local uint32_t subtitleOwner=0;
bool ru(){static const bool flag=std::getenv("GAMMA_ENGLISH")==nullptr;return flag;}
void log(const char* fmt,...){
#ifdef QA_MENU
 if(auto f=std::fopen("menu-events.log","a")){
  va_list ap;va_start(ap,fmt);std::vfprintf(f,fmt,ap);va_end(ap);std::fclose(f);
 }
#endif
}
bool readable(uint8_t* b,uint32_t a,size_t n,bool write=false){
 if(a<0x10000 || uint64_t(a)+n>0x100000000ull)return false;
 MEMORY_BASIC_INFORMATION mi{};auto p=b+a;
 if(!VirtualQuery(p,&mi,sizeof(mi))||mi.State!=MEM_COMMIT||(mi.Protect&(PAGE_NOACCESS|PAGE_GUARD)))return false;
 if(write&&!(mi.Protect&(PAGE_READWRITE|PAGE_EXECUTE_READWRITE|PAGE_WRITECOPY|PAGE_EXECUTE_WRITECOPY)))return false;
 return uintptr_t(p)+n<=uintptr_t(mi.BaseAddress)+mi.RegionSize;
}
uint8_t* addr(uint8_t*b,uint32_t a){return b+a;}
uint32_t word(uint8_t*b,uint32_t a){return _byteswap_ulong(*reinterpret_cast<const uint32_t*>(addr(b,a)));}
using Dictionary=std::unordered_map<std::string,std::string>;
Dictionary dictionary(){
 Dictionary dict{
#include "phrases.inc"
 {"Texture filtering","\xd0\xc1\xa2\xba\xb4\xc8\xe7\xa3\xc1\xca\x20\xb4\xc4\xbf\xb8\xb4\xaf\xc8"},
 };
 if(!ru())return dict;
 std::ifstream in(gamma_paths::assets()/L"ru-gamma.dat",std::ios::binary);
 char sig[4];uint32_t count=0;
 if(!in.read(sig,4)||memcmp(sig,"GRU1",4)||!in.read((char*)&count,4)||count>24000)return dict;
 Dictionary data;data.reserve(count);
 for(uint32_t i=0;i<count;++i){
   uint16_t n[2];
   if(!in.read((char*)n,4)||n[0]>3999||n[1]>3999||!n[0]||!n[1])return dict;
   std::string a(n[0],0),b(n[1],0);
   if(!in.read(a.data(),n[0])||!in.read(b.data(),n[1])||a.find('\0')!=a.npos||b.find('\0')!=b.npos)return dict;
   data.emplace(std::move(a),std::move(b));
 }
 dict.merge(data);LOGR("G3 RU dictionary: %zu",dict.size());return dict;
}
const std::string* translated(const std::string& s){
 static const Dictionary dict=dictionary();
 auto it=dict.find(s);
 if(it!=dict.end())return &it->second;
 if(s.empty() || s.size()>3900 || (s.find("  ")==s.npos && s.find_first_of("\t\r\n")==s.npos && s.back()!=' ' && s.front()!=' '))return nullptr;
 std::string plain;bool space=false;
 for(unsigned char c:s){
    if(c<=32){space=!plain.empty();continue;}
    if(space)plain+=' ';
    plain+=c;space=false;
 }
 it=dict.find(plain);return it==dict.end()?nullptr:&it->second;
}
std::string peek(uint8_t*b,uint32_t p){
 std::string ret;
 if(!p||p<0x10000 || p>0xffffdfff || (p&1))return ret;
 for(int i=0;i<4000;i++){
   if((!i||((p+i*2)&4095)==0) && !readable(b,p+2*i,2))return {};
   auto bytes=addr(b,p+2*i);
   auto ch=(bytes[0]<<8)|bytes[1];if(!ch)return ret;
   switch(ch){
    case 0x2026:ch=0x85;break;case 0x2013:ch=0x96;break;case 0x2014:ch=0x97;break;
    case 0x2018:ch=0x91;break;case 0x2019:ch=0x92;break;case 0x201c:ch=0x93;break;case 0x201d:ch=0x94;break;
   }
   if(ch>255 || (ch<32&&ch!=10&&ch!=13&&ch!=9))return {};
   ret+=char(ch);
 }
 return {};
}
using Entry=void(PPCContext&,uint8_t*);
auto reader(uint8_t* b){
 return [b](uint32_t a,uint8_t* p,size_t n){if(!readable(b,a,n))return false;memcpy(p,addr(b,a),n);return true;};
}
struct LocalText {
 uint32_t stack=0,pointer=0;
 LocalText(uint8_t* b,uint32_t sp,const std::string* t) {
   if(!t||t->empty()||t->size()>3999||sp<0x20000||sp>=0xe0000000)return;
   const auto bytes=uint32_t((t->size()*2+2+127)&~15u);
   if(!readable(b,sp-bytes-1024,bytes+1024,true))return;
   stack=sp-bytes-512;pointer=sp-bytes;
   auto pos=pointer;
   for(unsigned char ch:*t){b[pos++]=0;b[pos++]=ch;}
   b[pos]=b[pos+1]=0;
 }
 // Call fn with the translation in the given register, or with the original text if there is none.
 void call(PPCContext& ctx,uint8_t* b,unsigned reg,Entry* fn)const{
   if(!pointer){fn(ctx,b);return;}
   const auto sp=uint32_t(ctx.r[1]);
   ctx.r[reg]=pointer;ctx.r[1]=stack;
   fn(ctx,b);ctx.r[1]=sp;
 }
};
thread_local uint32_t settingsOwner=0,storageRow=0,storageLabel=0;
void watchSettings(uint8_t*b,uint32_t text){
 auto read=reader(b);
 auto id=ReadOriginalWidget(text,read);
 if(!id||id->symbol!=kTextChild)return;
 auto row=ReadOriginalWidget(id->parent,read);
 if(!row||row->definition!=kMenuItemTemplate||row->symbol!=WidgetSymbol("StorageOption"))return;
 auto root=ReadOriginalWidget(row->parent,read);
 if(!root||(root->definition!=kSettingsDefinition&&root->definition!=kFrontendSettingsDefinition))return;
 if(std::getenv("GAMMA_QA_MUTE")) LOGR("G3 found PC row %08X",text);
 settingsOwner=root->object;storageRow=row->object;storageLabel=text;
#ifdef QA_MENU
 if(!settingsTime)settingsTime=GetTickCount64();
#endif
 log("TRACE mapped %08x %08x %08x thread %lu at %.2f\n",settingsOwner,storageRow,storageLabel,GetCurrentThreadId(),title_seconds());
}
void watchFrontend(uint8_t*,uint32_t);
void setText(PPCContext& ctx,uint8_t*b,Entry* real,const char* op){
 const auto sp=uint32_t(ctx.r[1]),addr=uint32_t(ctx.r[4]);
 std::string t=peek(b,addr);
 if(ctx.lr==0x822aee68u && ru()){
    subtitleOwner=uint32_t(ctx.r[3]);
    log("TRACE subtitle %08x len=%zu\n",subtitleOwner,t.size());
 } else if(subtitleOwner==uint32_t(ctx.r[3]))subtitleOwner=0;
 auto matches=[&](const char* key){
   if(t==key)return true;
   if(!ru()||t.empty())return false;
   const auto* local=translated(key);
   return local&&*local==t;
 };
 if(matches("SETTINGS")||matches("EXTRAS")||matches("STORY"))watchFrontend(b,uint32_t(ctx.r[3]));
 if(matches("CHANGE STORAGE DEVICE"))watchSettings(b,uint32_t(ctx.r[3]));
 if(matches("Press START to Begin"))onTitle=true;
 if(matches("STORY")||matches("EXTRAS")||matches("SETTINGS"))onTitle=false;
#ifdef QA_MENU
 if(!titleTime && matches("Press START to Begin"))titleTime=GetTickCount64();
 if(matches("STORY"))inFrontend=true;
#endif
 static const std::string pcEntry="PC Settings";
 const auto* tr=(ru()&&!t.empty())?translated(t):nullptr;
#include "local_prompts.inc"
 static const std::string pcStart="Press Enter to begin";
 if(onTitle && matches("Press START to Begin") && GammaUseKeys())tr=ru()?translated(pcStart):&pcStart;
 if(matches("CHANGE STORAGE DEVICE"))tr=storageLabel==uint32_t(ctx.r[3])?(ru()?translated(pcEntry):&pcEntry):nullptr;
#ifdef QA_MENU
 if(*op=='s' && (t=="CHANGE STORAGE DEVICE" || t=="STORY" || t=="SETTINGS" || t=="INVERT X LOOK")){
   uint32_t obj=uint32_t(ctx.r[3]);
   for(int i=0;i<5 && readable(b,obj,132);i++){
     uint32_t res=word(b,obj+124), def=readable(b,res,12)?word(b,res+8):0;
     log("owner %s %08x vt=%08x p=%08x sym=%08x def=%08x defvt=%08x key=%08x\n",t.c_str(),obj,word(b,obj),word(b,obj+116),word(b,obj+12),def,readable(b,def,16)?word(b,def):0,readable(b,def,16)?word(b,def+12):0);
     obj=word(b,obj+116);
   }
 }
 static thread_local unsigned counter=0;
 if(!t.empty()&&counter++<820)log("%s %08x %08x at %08x translated=%d %.90s\n",op,uint32_t(ctx.r[3]),addr,(uint32_t)ctx.lr,tr!=nullptr,t.c_str());
#endif
 LocalText(b,sp,tr).call(ctx,b,4,real);
}
void event(PPCContext& ctx,uint8_t*b,Entry* fn,bool direct) {
 const uint32_t object=uint32_t(ctx.r[3]),context=uint32_t(ctx.r[4]);
 if(object && context){
   const auto sym=word(b,context);
#ifdef QA_MENU
   if(sym==0xe30f6d77 && !readyTime)readyTime=GetTickCount64();
   static thread_local std::unordered_set<uint32_t> syms;
   if((syms.size()<800 && syms.insert(sym).second)||object==settingsOwner||object==storageRow)
      log("seen d%d s=%08x obj=%08x ctx=%08x lr=%08x t=%.1f\n",direct,sym,object,context,(uint32_t)ctx.lr,title_seconds());
#endif
   if(sym==0x655fc260 || sym==0x7b526ef1 || sym==0x4f09f4af || sym==0x37340621 || sym==0x37aeaa65 || sym==0x8498e384 || sym==0xc409cb6a){
     auto read=reader(b);
     auto id=ReadOriginalWidget(object,read);
     if(id)log("ui d%d %08x root %08x def %08x key %08x\n",direct,sym,object,id->definition,id->symbol);
   }
 }
 fn(ctx,b);
}
}
#include "pc.inl"
extern "C" void __imp__sub_8271D340(PPCContext&,uint8_t*);
extern "C" void sub_8271D340(PPCContext& ctx,uint8_t* base) {gu::setText(ctx,base,__imp__sub_8271D340,"set");}
// The boot screen does not instantiate the menu's Text widget. Its string
// copy is called directly by the original USA loader at 822AE358.
extern "C" void __imp__sub_826C0D90(PPCContext&,uint8_t*);
extern "C" void sub_826C0D90(PPCContext& ctx,uint8_t* base) {
 if(ctx.lr==0x822ae35cu && gu::ru()){
    auto label=gu::peek(base,uint32_t(ctx.r[4]));
    if((label.starts_with("Loading")||label.starts_with("LOADING")) &&
        label.find_first_not_of(" .\t",7)==std::string::npos){
       const auto* ru=gu::translated("Loading");
       if(ru){
          const auto sp=uint32_t(ctx.r[1]);
          auto text=*ru+std::string(1+unsigned((GetTickCount64()/330)%3),'.');
          gu::LocalText tmp(base,sp,&text);
          if(tmp.pointer) {
             gu::log("BOOT loading %s count=%zu\n",label.c_str(),text.size());
             ctx.r[4]=tmp.pointer;ctx.r[1]=tmp.stack;
             __imp__sub_826C0D90(ctx,base);ctx.r[1]=sp;return;
          }
       }
    }
 }
 __imp__sub_826C0D90(ctx,base);
}
// Only the movie subtitle widget coming from the USA timed-text handler.
// Set its layout scale before EoR measures the line, so wrapping follows it.
// A local call in translated unit 51. The original setter keeps its exact ABI.
extern "C" double GammaSubtitleScale(uint32_t owner, double size) {
    return gu::subtitleOwner && owner==gu::subtitleOwner && size>0 && size<100 ? 1.24*size : size;
}
#ifdef QA_MENU
extern "C" void __imp__sub_825BAAC8(PPCContext&,uint8_t*);
extern "C" void sub_825BAAC8(PPCContext& ctx,uint8_t* base) {gu::event(ctx,base,__imp__sub_825BAAC8,false);}
extern "C" void __imp__sub_825BAC08(PPCContext&,uint8_t*);
extern "C" void sub_825BAC08(PPCContext& ctx,uint8_t* base) {gu::event(ctx,base,__imp__sub_825BAC08,true);}
#endif
extern "C" void __imp__sub_825D0ED8(PPCContext&,uint8_t*);
extern "C" void sub_825D0ED8(PPCContext& ctx,uint8_t* base) {
 const auto original=uint32_t(ctx.r[3]),sp=uint32_t(ctx.r[1]);
 const auto phrase=gu::peek(base,original);
#ifdef QA_MENU
 if(!titleTime && phrase.find("Press START")!=std::string::npos)titleTime=GetTickCount64();
 static unsigned logged=0;
 if(logged++<500)gu::log("line %08x %08x %.105s\n",original,(uint32_t)ctx.lr,phrase.c_str());
 if(phrase.empty()&&gu::readable(base,original,28)){
   auto p=gu::addr(base,original);
   gu::log("wide %08x %08x %08x %08x %08x\n",original,gu::word(base,original),gu::word(base,original+4),gu::word(base,original+8),gu::word(base,original+12));
 }
#endif
 const auto* translated=gu::ru()&&!phrase.empty()&&phrase!="CHANGE STORAGE DEVICE"?gu::translated(phrase):nullptr;
 gu::LocalText(base,sp,translated).call(ctx,base,3,__imp__sub_825D0ED8);
}
