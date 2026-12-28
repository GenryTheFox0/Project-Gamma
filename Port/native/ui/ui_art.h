#include "paths.h"
// Project GAMMA / GenryTheFox. Win32 front-end resources, sampled by real EoR draws.
// The user's original PNGs are kept intact. No presentation hook or second window.
#pragma once
#include <windows.h>
#include <wincodec.h>
#include <wrl/client.h>
#include <cstdint>
#include <cstdlib>
#include <algorithm>
#include <cstdio>
#include <vector>
#include <string>
#include <cstring>
namespace gamma_native {
using Microsoft::WRL::ComPtr;
enum : uint32_t { Title=0x995AD5DCu, Loading=0x9426D314u, Notice=0x7C2B9C7Au };
struct Surface {
 uint32_t width=0, height=0;
 std::vector<uint8_t> pixels;
};
inline void note(const char* type,uint32_t id,uint32_t w,uint32_t h){
 if(auto* f=std::fopen("gamma-native.log","a")){
    std::fprintf(f,"UI %s 0x%08X %ux%u\n",type,id,w,h);
    std::fclose(f);
 }
}
inline uint64_t fingerprint(const uint8_t* src) {
 uint64_t h=14695981039346656037ull;
 for(unsigned i=0;i<4096;i++)h=(h^src[i])*1099511628211ull;
 return h;
}
// Require two distinct pages including authored detail. Corner pages of these
// assets are identical to solid black/transparent UI surfaces.
inline uint32_t match(const uint8_t* src,size_t span,uint32_t w,uint32_t h,uint32_t fmt) {
 if(!src || span<135168)return 0;
 uint32_t id=0;uint64_t left=0,right=0;size_t mid=0;
 if(w==512&&h==256&&fmt==6){id=Title;mid=262144;left=0xee28d31934cafa23ull;right=0xd7c860d0c0a9c7b8ull;}
 if(w==1280&&h==720&&fmt==6){id=Loading;mid=1884160;left=0x854fb48020e6b820ull;right=0xa15770d879bb2405ull;}
 if(w==960&&h==720&&fmt==18){id=Notice;mid=196608;left=0x229c7e98ef9712a4ull;right=0x16f8fded18aab779ull;}
 if(!id||span<mid+4096)return 0;
 if(std::getenv("GAMMA_ENGLISH") && !(id==Title && _wgetenv(L"GAMMA_UI_TITLE"))
    && !(id==Loading && _wgetenv(L"GAMMA_UI_LOADING")))return 0;
 return fingerprint(src+131072)==left && fingerprint(src+mid)==right ? id:0;
}
struct Apartment {
 HRESULT hr=CoInitializeEx(nullptr,COINIT_MULTITHREADED);
 ~Apartment(){if(SUCCEEDED(hr))CoUninitialize();}
};
inline bool loadPng(const wchar_t* file,Surface& pic) {
 Apartment com;
 if(FAILED(com.hr)&&com.hr!=RPC_E_CHANGED_MODE)return false;
 ComPtr<IWICImagingFactory> factory;ComPtr<IWICBitmapDecoder> decoder;
 ComPtr<IWICBitmapFrameDecode> frame;ComPtr<IWICFormatConverter> convert;
 if(FAILED(CoCreateInstance(CLSID_WICImagingFactory,nullptr,CLSCTX_INPROC_SERVER,IID_PPV_ARGS(&factory)))||
    FAILED(factory->CreateDecoderFromFilename(file,nullptr,GENERIC_READ,WICDecodeMetadataCacheOnDemand,&decoder))||
    FAILED(decoder->GetFrame(0,&frame))||FAILED(frame->GetSize(&pic.width,&pic.height))||
    !pic.width||!pic.height||pic.width>4096||pic.height>4096||
    FAILED(factory->CreateFormatConverter(&convert))||
    FAILED(convert->Initialize(frame.Get(),GUID_WICPixelFormat32bppBGRA,WICBitmapDitherTypeNone,nullptr,0,WICBitmapPaletteTypeCustom)))return false;
 pic.pixels.resize(size_t(pic.width)*pic.height*4u);
 return SUCCEEDED(convert->CopyPixels(nullptr,pic.width*4u,UINT(pic.pixels.size()),pic.pixels.data()));
}
inline bool asset(const wchar_t* key,const wchar_t* fallback,Surface& pic,uint32_t id,uint32_t w,uint32_t h){
 if(const auto* chosen=_wgetenv(key); chosen && *chosen){
    if(loadPng(chosen,pic)&&pic.width==w&&pic.height==h){note("mod",id,w,h);return true;}
    note("invalid-mod",id,pic.width,pic.height);
 }
 return !std::getenv("GAMMA_ENGLISH") && loadPng(fallback,pic) && pic.width==w && pic.height==h;
}
inline bool titlePanel(Surface& target){
 Surface src;if(!asset(L"GAMMA_UI_TITLE",(gamma_paths::assets()/L"RU/Title.png").c_str(),src,Title,1280,720))return false;
 if(src.width!=1280||src.height!=720)return false;
 target.width=1536;target.height=768;
 target.pixels.assign(target.width*target.height*4,0);
 // Original 2:1 sprite. Center the visible wordmark rather than the black matte.
 // Convert the untextured black matte into coverage to preserve the live alley.
 for(unsigned y=0;y<708;y++) for(unsigned x=0;x<src.width;x++){
    auto p=src.pixels.data()+4*(y*src.width+x);
    auto q=target.pixels.data()+4*((y+60)*target.width+x+128);
    const int v=std::max({int(p[0]),int(p[1]),int(p[2])});
    if(v<=3)continue;
    std::memcpy(q,p,3);q[3]=uint8_t(std::min(255,(v-3)*4));
 }
 return true;
}
inline uint32_t color565(uint32_t c) {
 const uint32_t r=(c>>11)&31,g=(c>>5)&63,b=c&31;
 return 0xff000000u|(((r*255+15)/31)<<16)|(((g*255+31)/63)<<8)|((b*255+15)/31);
}
inline uint32_t logoSample(const uint8_t* data,uint32_t x,uint32_t y){
 const unsigned bx=x/4,by=y/4;
 const unsigned index=(((by/32)*8+bx/32)*64+((by/2)&7)*8+(bx&7))*8;
 const unsigned off=((by&1)<<4)|((((bx>>3)&3)^((by>>3&1)<<1))<<6)|((by>>4&1)<<11)|
                 (index&15)|((index&16)<<1)|((index&224)<<3)|((index>>8)<<12);
 if(off>393216-8)return 0xff000000u;
 uint16_t cs[2];uint32_t pattern;
 memcpy(cs,data+off,4);memcpy(&pattern,data+off+4,4);
 const uint32_t k=(pattern>>(2*((y&3)*4+(x&3))))&3;
 if(k<2)return color565(cs[k]);
 if(cs[0]<=cs[1]&&k==3)return 0xff000000u;
 uint32_t result=0xff000000u;
 for(unsigned shift=0;shift<24;shift+=8){
    uint32_t a=(color565(cs[0])>>shift)&255,b=(color565(cs[1])>>shift)&255;
    result|=(cs[0]<=cs[1]?(a+b)/2:k==2?(2*a+b)/3:(a+2*b)/3)<<shift;
 }
 return result;
}
// Keep the licensed marks from the matching game resource and typeset the
// notice independently on Windows, at twice the original pixel density.
inline bool noticePanel(Surface& out, const uint8_t* src,size_t available) {
 if(!src||available<393216)return false;
 constexpr unsigned W=1920,H=1440;
 BITMAPINFO bm{};bm.bmiHeader.biSize=sizeof(BITMAPINFOHEADER);
 bm.bmiHeader.biWidth=W;bm.bmiHeader.biHeight=-int(H);bm.bmiHeader.biPlanes=1;
 bm.bmiHeader.biBitCount=32;bm.bmiHeader.biCompression=BI_RGB;
 HDC dc=CreateCompatibleDC(nullptr); if(!dc)return false;
 void* data=nullptr;HBITMAP image=CreateDIBSection(dc,&bm,DIB_RGB_COLORS,&data,nullptr,0);
 if(!image||!data){if(image)DeleteObject(image);DeleteDC(dc);return false;}
 auto orig=SelectObject(dc,image);
 std::memset(data,0,size_t(W)*H*4);
 SetBkMode(dc,TRANSPARENT);SetTextColor(dc,RGB(186,187,190));
 static const wchar_t* lines[]={
  L"© SEGA. Все права защищены. Знак SEGA зарегистрирован в Ведомстве США по патентам и товарным знакам. SEGA и логотип SEGA являются товарными знаками или зарегистрированными товарными знаками SEGA Corporation.",
  L"Фильм «Невероятный Халк» © 2008 MVL Film Finance LLC. Marvel, «Невероятный Халк», имена и образы персонажей — товарные знаки и объекты авторского права © 2008 Marvel Entertainment, Inc. и её дочерних компаний. Все права защищены.",
  L"Дополнительные материалы © 2008 Edge of Reality Ltd. Все права защищены. Название и логотип Edge of Reality — зарегистрированные товарные знаки Edge of Reality Ltd. Все права защищены.",
  L"В игре «Невероятный Халк» используется Havok™. © 1999–2008 Havok.com Inc. и её лицензиары. Все права защищены. Подробности на сайте www.havok.com.",
  L"Инструменты разработки и связанные с ними технологии предоставлены по лицензии CRI Middleware, Inc. © 2007, 2008 CRI Middleware, Inc. Все права защищены.",
  L"Звуковая система FMOD Ex предоставлена Firelight Technologies. Название и логотип DemonWare © 2006 DemonWare Ltd."
 };
 constexpr auto flags=DT_WORDBREAK|DT_NOPREFIX|DT_LEFT|DT_TOP|DT_NOCLIP;
 bool drawn=false;
 for(int size=38;size>=24&&!drawn;--size){
    HFONT font=CreateFontW(-size,0,0,0,FW_NORMAL,0,0,0,DEFAULT_CHARSET,OUT_TT_PRECIS,
                  CLIP_DEFAULT_PRECIS,ANTIALIASED_QUALITY,DEFAULT_PITCH,L"Segoe UI");
    if(!font)break;
    auto previous=SelectObject(dc,font);
    int total=0;
    for(auto line:lines){RECT r{0,0,1560,1200};total+=DrawTextW(dc,line,-1,&r,flags|DT_CALCRECT)+18;}
    if(total>108&&total<=795){
       int y=165+(795-total)/2;
       for(auto line:lines){
          RECT r{180,y,1740,970};y+=DrawTextW(dc,line,-1,&r,flags)+18;
       }
       drawn=true;
    }
    SelectObject(dc,previous);DeleteObject(font);
 }
 GdiFlush();
 out.width=W;out.height=H;
 auto* bytes=static_cast<uint8_t*>(data);
 out.pixels.assign(bytes,bytes+size_t(W)*H*4);
 SelectObject(dc,orig);DeleteObject(image);DeleteDC(dc);
 if(!drawn)return false;
 for(unsigned i=3;i<out.pixels.size();i+=4)out.pixels[i]=255;
 for(unsigned y=464;y<595;y++) for(unsigned x=200;x<790;x++){
    auto c=logoSample(src,x,719-y);
    for(unsigned iy=0;iy<2;iy++)for(unsigned ix=0;ix<2;ix++)
        memcpy(out.pixels.data()+4*((y*2+iy)*W+x*2+ix),&c,4);
 }
 return true;
}
inline bool prepare(uint32_t id,const uint8_t* src,size_t span,Surface& pic){
 if(id==Title)return titlePanel(pic);
 if(id==Loading)return asset(L"GAMMA_UI_LOADING",(gamma_paths::assets()/L"RU/Loading.png").c_str(),pic,Loading,1360,752);
 if(id==Notice)return noticePanel(pic,src,span);
 return false;
}
}
