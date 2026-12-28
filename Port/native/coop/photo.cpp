#include "coop/settings.h"
#include "awards.h"
#include "coop/locales.h"
#include "coop/photo.h"
#include "app/app.h"
#include "paths.h"
#include <cstdlib>
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <mutex>
#ifndef P2099_INPUT_HEADLESS
#include <imgui.h>
#endif

namespace photo {
namespace {
struct Look {
    const char* ru;
    const char* en;
    float contrast,saturation,warmth;
};
// Genry's Beta 5 photo_mode.cpp colour controls. The original Neon grade
// also split-tones the light and shadows; here the renderer exposes global
// adjustments, so only its contrast and saturation are carried across.
constexpr Look looks[]={
    {"Оригинал","Original",1,1,0},
    {"Ледяной город","Ice City",1.08f,.93f,-.34f},
    {"Тёплая плёнка","Warm film",1.04f,.91f,.32f},
    {"Монохром","Noir",1.23f,0,0},
    {"Сталь","Steel",1.10f,.42f,-.10f},
    {"Сепия","Sepia",1,.5f,.23f},
    {"Гамма","Gamma",1.12f,1.18f,0},
};
struct Model {
    Settings image{};
    int preset=0;
    bool visible=true,grid=false,modified=false,clean=true;
};
std::atomic<bool> active{false}, save_request{false};
std::atomic<uint64_t> toast_until{0},block_until{0};
std::atomic<bool> success{false};
ImFont* bold=nullptr;
bool cyrillic=false;
bool russian=false;
std::mutex lock;
Model model;

void ApplyLook(int i){
    auto& p=model.image;
    model.preset=i;
    model.modified=false;
    p.ev=0;p.vignette=0;
    p.contrast=looks[i].contrast;p.saturation=looks[i].saturation;p.warmth=looks[i].warmth;
}
void Zoom(float amount){
    auto& p=model.image;
    p.zoom=std::clamp(std::round((p.zoom+amount)*10.f)/10.f,1.f,3.f);
    if(p.zoom<=1.f)p.panX=p.panY=0;
}
}

bool Supported(){return app::Get().renderer==app::Renderer::D3D12;}
bool Clean(){std::lock_guard g(lock);return Active()&&model.clean;}
bool Take(){return save_request.exchange(false);}
void Saved(bool ok){success.store(ok);toast_until.store(GetTickCount64()+2400);}
bool SuppressInput(){return Active()||GetTickCount64()<block_until.load();}
void InitFonts(){
   russian=!std::getenv("GAMMA_ENGLISH");
   wchar_t dir[MAX_PATH]{};
   auto length=GetWindowsDirectoryW(dir,MAX_PATH);
   if(!length || length>=MAX_PATH)return;
   auto f=std::filesystem::path(dir)/L"Fonts"/L"segoeui.ttf";
   if(GetFileAttributesW(f.c_str())==INVALID_FILE_ATTRIBUTES)return;
   char path[4*MAX_PATH]{};
   if(!WideCharToMultiByte(CP_UTF8,0,f.c_str(),-1,path,sizeof(path),nullptr,nullptr))return;
   auto* atlas=ImGui::GetIO().Fonts;
   cyrillic=atlas->AddFontFromFileTTF(path,23.f,nullptr,atlas->GetGlyphRangesCyrillic())!=nullptr;
   f=std::filesystem::path(dir)/L"Fonts"/L"segoeuib.ttf";
   if(GetFileAttributesW(f.c_str())!=INVALID_FILE_ATTRIBUTES && WideCharToMultiByte(CP_UTF8,0,f.c_str(),-1,path,sizeof(path),nullptr,nullptr))
   {
      bold=atlas->AddFontFromFileTTF(path,35.f,nullptr,atlas->GetGlyphRangesCyrillic());
      ImFontConfig cfg;cfg.OversampleH=1;cfg.OversampleV=1;
      atlas->AddFontFromFileTTF(path,78.f,&cfg,atlas->GetGlyphRangesCyrillic());
   }
}
void Render(double){

   bool ru=locale_id.load()==1&&cyrillic;
   Draw(ru);
   if(GetTickCount64()>=toast_until.load())return;
   const auto* v=ImGui::GetMainViewport();
   const char* text=success.load()?loc("Снимок в папке Photos","Saved to Photos"):loc("Ошибка записи PNG","PNG save failed");
   auto* draw=ImGui::GetForegroundDrawList();
   float w=ImGui::CalcTextSize(text).x+32;
   ImVec2 pt(v->WorkPos.x+v->WorkSize.x-w-20.f,v->WorkPos.y+9.f);
   draw->AddRectFilled(pt,{pt.x+w,pt.y+43},IM_COL32(5,16,12,241),7);
   draw->AddText({pt.x+16,pt.y+8},success.load()?IM_COL32(194,244,125,255):IM_COL32(255,161,99,255),text);
}
bool Active(){return active.load(std::memory_order_acquire);}
Settings Get(){
    if(!Active())return {};
    std::lock_guard guard(lock);
    return Active()?model.image:Settings{};
}
void Reset(){
    std::lock_guard guard(lock);
    model={};block_until=GetTickCount64()+170;active.store(false,std::memory_order_release);
}
bool Message(uint32_t msg,uintptr_t wp,intptr_t lp){
    // Let Windows handle its shortcuts, including Alt+F4. The window
    // thread routes F5 to the normal screenshot path.
    if(gamma_awards::Message(msg,wp,lp))return true;
    if(gamma_menu::Key(msg,wp,lp))return true;
    if(msg==WM_SYSKEYDOWN||msg==WM_SYSKEYUP)return false;
    const bool key=msg==WM_KEYDOWN||msg==WM_KEYUP;
    if(msg==WM_DESTROY || msg==WM_CLOSE){if(Active())Reset();return false;}
    if(key && wp==VK_F5){if(msg==WM_KEYDOWN && !(uintptr_t(lp)&(1ull<<30)))save_request.store(true);return true;}
    const bool first=(uintptr_t(lp)&(1ull<<30))==0;
    if(key && wp==VK_F4){
        if(!Supported()&&!Active())return false;
        if(msg==WM_KEYDOWN&&first){
            std::lock_guard guard(lock);
            model={};block_until=GetTickCount64()+170;active.store(!Active(),std::memory_order_release);
        }
        return true;
    }
    if(!Active())return false;
    if(!Supported()){Reset();return false;}
    if(msg==WM_MOUSEWHEEL){
        std::lock_guard guard(lock);
        const auto d=short(HIWORD(wp));
        if(d)Zoom(d>0?.1f:-.1f);
        return true;
    }
    if(!key)return (msg>=WM_MOUSEFIRST&&msg<=WM_MOUSELAST);
    if(msg!=WM_KEYDOWN)return true;
    if(wp==VK_ESCAPE){Reset();return true;}
    std::lock_guard guard(lock);
    auto& p=model.image;
    if(wp>='1'&&wp<='7'){if(first)ApplyLook(int(wp-'1'));return true;}
    auto grade=[](float& value,float delta,float lo,float hi){
        value=std::clamp(std::round((value+delta)*100.f)/100.f,lo,hi);
        model.modified=true;
    };
    auto pan=[&](float& value,float delta){
        if(p.zoom>1.f)value=std::clamp(value+delta,-1.f,1.f);
    };
    switch(wp){
        case VK_TAB:if(first)model.clean=!model.clean;break;
        case 'H': if(first)model.visible=!model.visible;break;
        case 'G': if(first)model.grid=!model.grid;break;
        case 'R': if(first){model.image={};ApplyLook(0);}break;
        case VK_OEM_PLUS:case VK_ADD:Zoom(.1f);break;
        case VK_OEM_MINUS:case VK_SUBTRACT:Zoom(-.1f);break;
        case VK_LEFT:pan(p.panX,-.05f);break;
        case VK_RIGHT:pan(p.panX,.05f);break;
        case VK_UP:pan(p.panY,-.05f);break;
        case VK_DOWN:pan(p.panY,.05f);break;
        case 'Q':case 'E':grade(p.ev,wp=='Q'?-.1f:.1f,-2.f,2.f);break;
        case 'A':case 'D':grade(p.contrast,wp=='A'?-.05f:.05f,.5f,1.5f);break;
        case 'Z':case 'X':grade(p.saturation,wp=='Z'?-.05f:.05f,0.f,2.f);break;
        case 'W':case 'S':grade(p.warmth,wp=='W'?-.05f:.05f,-1.f,1.f);break;
        case 'C':case 'V':grade(p.vignette,wp=='C'?-.05f:.05f,0.f,1.f);break;
    }
    return true;
}

bool Visible(){
    if(!Active())return false;
    std::lock_guard guard(lock);
    return model.visible;
}
Settings Preset(unsigned i){
    const auto& l=looks[std::min(i,6u)];
    Settings a{};a.contrast=l.contrast;a.saturation=l.saturation;a.warmth=l.warmth;
    return a;
}
Panel Layout(float w,float h){
    float s=std::min({1.45f,h/864.f,w/1380.f});
    return {std::round(38*s),std::round((h-732*s)*.5f),s};
}
void Draw(bool ru){
    if(!Active()||!ImGui::GetCurrentContext())return;
    std::lock_guard guard(lock);
    if(!model.visible || !Active())return;
    auto& m=model;
    auto& p=m.image;
    const auto size=ImGui::GetIO().DisplaySize;
    if(size.x<300||size.y<220)return;
    const auto box=Layout(size.x,size.y);
    const float s=box.scale,x=box.left,y=box.top;
    const float W=(size.x-x*2)/s, H=(size.y-y*2)/s;
    auto* out=ImGui::GetForegroundDrawList();
    const auto mouse=ImGui::GetIO().MousePos;
    const float mx=(mouse.x-x)/s,my=(mouse.y-y)/s;
    const bool down=ImGui::IsMouseDown(0), click=ImGui::IsMouseClicked(0);
    static int drag=-1;
    if(!down||click)drag=-1;
    auto hover=[&](float a,float b,float w,float h){return mx>=a&&mx<a+w&&my>=b&&my<b+h;};
    auto at=[&](float u,float v){return ImVec2(std::round(x+u*s),std::round(y+v*s));};
    auto tr=[&](const char* a,const char* b){return loc(a,b);};
    constexpr ImU32 acid=IM_COL32(190,251,68,255),white=IM_COL32(246,249,242,255);
    constexpr ImU32 soft=IM_COL32(192,202,196,255),muted=IM_COL32(143,161,153,255);
    constexpr ImU32 ink=IM_COL32(12,17,17,252),edge=IM_COL32(79,98,87,135);
    constexpr ImU32 chip=IM_COL32(41,52,48,251),black=IM_COL32(15,27,19,255);
    auto fill=[&](float a,float b,float w,float h,ImU32 col,float r=0){
        out->AddRectFilled(at(a,b),at(a+w,b+h),col,r*s);
    };
    auto line=[&](float u,float v,float u2,float v2,ImU32 c,float thick=1){
        out->AddLine(at(u,v),at(u2,v2),c,std::max(.9f,s*thick));
    };
    auto text=[&](float u,float v,float h,ImU32 c,const char* str,int align=0,bool strong=false){
        auto* font=strong&&bold?bold:ImGui::GetFont();
        auto pt=at(u,v);
        if(align)pt.x=std::round(pt.x-font->CalcTextSizeA(s*h,10000.f,0,str).x*(align==1?.5f:1.f));
        out->AddText(font,s*h,pt,c,str);
    };
    auto key=[&](float a,float b,float w,const char* name,bool hi=false){
        fill(a,b,w,21,hi?acid:chip,4);text(a+w/2,b+2,15,hi?black:white,name,1,true);
    };
    if(m.grid){
        const float aspect=app::Widescreen()?16.f/9.f:4.f/3.f;
        float width=std::min(size.x,size.y*aspect),height=width/aspect;
        float lx=(size.x-width)*.5f,ty=(size.y-height)*.5f;
        for(int i=1;i<3;i++){
            float gx=lx+i*width/3.f,gy=ty+i*height/3.f;
            out->AddLine({gx,ty},{gx,ty+height},IM_COL32(245,255,247,114),1.f);
            out->AddLine({lx,gy},{lx+width,gy},IM_COL32(245,255,247,114),1.f);
        }
    }
    // A real strip of seven differently graded miniatures of the held frame
    // has just been drawn by D3D12 under the apertures in this panel.
    fill(0,0,396,158,ink,10);fill(0,142,396,16,ink);
    fill(0,220,396,512,ink,10);fill(0,220,396,16,ink);
    fill(0,158,22,62,ink);fill(374,158,22,62,ink);
    for(int i=1;i<7;++i)fill(22+i*51-5,158,5,62,ink);
    out->AddRect(at(0,0),at(396,732),edge,10*s,0,1.3f*s);
    // Slashed Gamma badge.
    for(int j=0;j<3;j++){
        float q=23+j*7;
        out->AddQuadFilled(at(q+4,23),at(q+9,23),at(q+4,35),at(q-1,35),acid);
    }
    text(55,20,16,acid,"PROJECT  GAMMA",0,true);
    text(22,43,35,white,tr("Фоторежим","Photo Mode"),0,true);
    const bool reset=hover(258,44,117,36);
    fill(258,44,117,36,reset?chip:IM_COL32(32,40,38,255),6);
    key(266,51,24,"R");text(294,53,locale_id>=2?14:17,reset?acid:soft,tr("Сброс","Reset"),0,true);
    if(reset&&click){m.image={};ApplyLook(0);}
    line(22,99,374,99,edge);
    text(22,116,17,muted,tr("ФИЛЬТР","FILTER"),0,true);
    text(374,112,22,white,tr(looks[m.preset].ru,looks[m.preset].en),2,true);
    for(int i=0;i<7;++i){
        float a=22+i*51;
        const bool hot=hover(a,158,46,62);
        if(click&&hot)ApplyLook(i);
        auto mark=i==m.preset?acid:hot?white:edge;
        out->AddRect(at(a,158),at(a+46,220),mark,1*s,0,(i==m.preset?2.6f:1.0f)*s);
        char num[2]={char('1'+i),0};
        fill(a+3,198,16,19,i==m.preset?acid:IM_COL32(4,9,8,207),2);
        text(a+11,199,15,i==m.preset?black:white,num,1,true);
    }
    auto row=[&](int i,const char* sym,const char* name,float& v,float lo,float hi,float mid,float step){
        float y0=247.f+54.f*i;
        const bool hot=hover(20,y0-4,356,48);
        if(hot&&click)drag=i;
        if(drag==i && down){
            const auto frac=std::clamp((mx-25.f)/347.f,0.f,1.f);
            v=std::clamp(std::round((lo+(hi-lo)*frac)/step)*step,lo,hi);
            if(i==0 && v<=1)p.panX=p.panY=0;
            if(i)m.modified=true;
        }
        if(hot && ImGui::IsMouseDoubleClicked(0)){v=mid;drag=-1;if(!i)p.panX=p.panY=0;}
        auto active=hot||drag==i;
        text(22,y0,19,active?acid:white,name,0,true);
        text(272,y0+2,15,muted,sym,2);
        char value[24]{};
        std::snprintf(value,sizeof(value),i==0?"%.1fx":i==1?"%+.1f EV":"%.2f",v);
        text(374,y0,18,acid,value,2,true);
        float normal=25.f+347.f*(mid-lo)/(hi-lo),cur=25.f+347.f*(v-lo)/(hi-lo);
        fill(25,y0+32,347,3,IM_COL32(64,78,71,255),1);
        fill(std::min(normal,cur),y0+32,std::abs(normal-cur),3,acid,1);
        line(normal,y0+29,normal,y0+38,muted,1);
        out->AddCircleFilled(at(cur,y0+33.5f),(active?7.f:5.f)*s,active?acid:white);
    };
    row(0,"- / +",tr("Масштаб","Zoom"),p.zoom,1,3,1,.1f);
    row(1,"Q / E",tr("Экспозиция","Exposure"),p.ev,-2,2,0,.1f);
    row(2,"A / D",tr("Контраст","Contrast"),p.contrast,.5f,1.5f,1,.01f);
    row(3,"Z / X",tr("Насыщенность","Saturation"),p.saturation,0,2,1,.01f);
    row(4,"W / S",tr("Температура","Temperature"),p.warmth,-1,1,0,.01f);
    row(5,"C / V",tr("Виньетка","Vignette"),p.vignette,0,1,0,.01f);
    line(22,574,374,574,edge);
    auto toggle=[&](int u,const char* k,const char* label,bool on){
        bool hot=hover(u,591,170,41);
        fill(u,591,170,41,hot?chip:IM_COL32(30,40,36,255),6);
        key(u+9,601,37,k);
        text(u+55,601,17,white,label,0,true);
        fill(u+126,603,33,17,on?acid:muted,9);
        out->AddCircleFilled(at(u+(on?150:135),611.5f),6*s,black);
        return hot && click;
    };
    if(toggle(22,"G",tr("Сетка","Grid"),m.grid))m.grid=!m.grid;
    if(toggle(204,"Tab","HUD",!m.clean))m.clean=!m.clean;
    const bool shutter=hover(22,652,352,58);
    fill(22,652,352,58,shutter?IM_COL32(215,255,129,255):acid,7);
    out->AddRect(at(42,673),at(66,690),black,3*s,0,2*s);
    out->AddCircle(at(54,681),5*s,black,20,2*s);
    fill(49,669,10,5,black,1);
    text(85,668,22,black,tr("Сохранить кадр","Save photo"),0,true);
    fill(321,668,37,26,black,4);text(339,670,18,acid,"F5",1,true);
    if(shutter&&click)save_request.store(true);
    char res[72]{};std::snprintf(res,sizeof(res),"%u × %u    /    PNG",unsigned(size.x),unsigned(size.y));
    fill(W-221,0,221,40,ink,6);
    fill(W-205,13,4,14,acid,1);fill(W-198,13,4,14,acid,1);
    text(W-16,10,17,white,res,2,true);
    const float wid=422.f;
    float bx=W-wid;
    fill(bx,H-45,wid,45,ink,7);
    key(bx+12,H-33,25,"H");text(bx+45,H-32,16,soft,tr("Скрыть панель","Hide panel"));
    key(bx+(176),H-33,38,"Esc");
    text(bx+(222),H-32,16,white,tr("Вернуться в игру","Resume game"),0,true);
    if(hover(bx,H-45,wid,45)&&click){
        if(mx<bx+(167))m.visible=false;
        else{block_until=GetTickCount64()+170;active=false;}
    }
    if(p.zoom>1.f&&hover(407,45,W-407,H-100)){
        if(click)drag=8;
        if(down&&drag==8){
            const auto d=ImGui::GetIO().MouseDelta;
            const float m=2.f/(p.zoom-1.f);
            p.panX=std::clamp(p.panX-d.x*m/size.x,-1.f,1.f);
            p.panY=std::clamp(p.panY-d.y*m/size.y,-1.f,1.f);
        }
    }
}
} // namespace photo
