// GAMMA | Achievements and safe exit. Lives on the game's D3D12 render
// thread. The window and the game can request a view, never draw into it.
#include "awards.h"
#include "awards_strings.h"
#include "app/app.h"
#include "core/input.h"
#include "core/log.h"
#include "coop/photo.h"
#include "coop/locales.h"
#include "profiles.h"
#include "pc_host.h"
#include "xam/xam.h"
#include "imgui.h"
#include <windows.h>
#include <algorithm>
#include <atomic>
#include <array>
#include <cmath>
#include <cstdio>
#include <ctime>
#include <cstring>
#include <deque>
#include <mutex>
#include <string>
#include <utility>
#include <vector>

namespace kernel { bool RequestSaveSafeExit(bool (*)()); }
namespace xam { std::vector<Achievement> GammaLocalizedAwards(int); }

namespace gamma_awards {
namespace {
using u64=uint64_t;
using Text=std::string;
using Award=xam::Achievement;
enum class Page { Closed, Collection, Quit };
std::atomic<Page> page{Page::Closed};
std::atomic<unsigned> notice{0};
std::atomic<u64> muteUntil{0};
std::atomic<bool> ready{false};
std::mutex queueLock;
std::deque<unsigned> commands;
void change(Page next){
    {
        std::lock_guard lock(queueLock);
        commands.clear();
        muteUntil=GetTickCount64()+230;
        page.store(next,std::memory_order_release);
    }
    gamma_pc::ClearKeys();
    if(auto w=static_cast<HWND>(app::Window()))PostMessageW(w,WM_APP+0x4B,0,0);
}
void open(Page next){
    if(ready.load()&&!photo::Active()&&page.load()==Page::Closed)change(next);
}
void push(unsigned action){
    std::lock_guard lock(queueLock);
    if(page!=Page::Closed && commands.size()<24)commands.push_back(action);
}
bool requestWindowClose(){
    auto w=static_cast<HWND>(app::Window());
    return w&&PostMessageW(w,WM_CLOSE,0,0)!=FALSE;
}
const char* tr(const char* en,const char* ru,const char* es,const char* pt,const char* fr){
    switch(photo::locale_id.load()){
    case 1:return ru;case 2:return es;case 3:return pt;case 4:return fr;
    default:return en;
    }
}
const char* backText(){return tr("Back","Назад","Atrás","Voltar","Retour");}
const char* quitText(){return tr("Exit game","Выйти из игры","Salir del juego","Sair do jogo","Quitter le jeu");}
const char* nameText(){return tr("Achievements","Достижения","Logros","Conquistas","Succès");}
const char* pts(){return tr("PTS","ОЧК.","PTS","PTS","PTS");}
Text num(unsigned n){return std::to_string(n);}
Text two(unsigned n){return (n<10?"0":"")+num(n);}
Text day(u64 timestamp){
    time_t at=time_t(timestamp);std::tm local{};
    if(localtime_s(&local,&at))return {};
    return two(local.tm_mday)+"."+two(local.tm_mon+1)+"."+num(local.tm_year+1900);
}
// Normalize punctuation outside the atlas. Keep diacritics and Cyrillic.
Text readable(Text t){
    for(auto [from,to]:{std::pair{"’","'"},{"‘","'"},{"“","\""},{"”","\""},{"…","..."},{"—","-"},{"–","-"},{" "," "}}){
        auto at=t.find(from);
        while(at!=Text::npos){t.replace(at,std::strlen(from),to);at=t.find(from,at+1);}
    }
    return t;
}
using Col=ImU32;
constexpr Col ice=IM_COL32(241,246,242,255), gray=IM_COL32(163,186,181,255),
    acid=IM_COL32(193,251,92,255), gold=IM_COL32(255,208,109,255),
    ink=IM_COL32(14,24,24,255), rule=IM_COL32(125,170,157,60);
Col alpha(Col color,float factor){
    return (color&0xffffffu)|(uint32_t(float(color>>24)*std::clamp(factor,0.f,1.f))<<24);
}
float ease(float x){x=std::clamp(x,0.f,1.f);return 1.f-(1.f-x)*(1.f-x)*(1.f-x);}
struct Canvas {
    ImDrawList* dl=ImGui::GetForegroundDrawList();
    ImGuiIO& io=ImGui::GetIO();
    float width=io.DisplaySize.x,height=io.DisplaySize.y;
    float s=std::min(width/1600.f,height/900.f);
    float ox=(width-1600*s)*.5f,oy=(height-900*s)*.5f;
    const Icon& icon;
    float fade=1.f;
    float shift=0.f;
    explicit Canvas(const Icon& get):icon(get){}
    ImVec2 pt(float x,float y)const{return {ox+(x+shift)*s,oy+y*s};}
    ImFont* font(bool title=false)const{
        auto& f=io.Fonts->Fonts;
        return title&&f.Size>1?f[1]:f.Size?f[0]:ImGui::GetFont();
    }
    float measure(float size,const Text& t,bool heavy=true)const{
        return font(heavy)->CalcTextSizeA(size,100000,0,t.c_str()).x;
    }
    float text(float x,float y,float size,Col c,const Text& t,bool heavy=true,float max=0,float align=0)const{
        if(t.empty())return 0;
        auto* f=font(heavy);
        if(heavy&&size>=44&&io.Fonts->Fonts.Size>=3)f=io.Fonts->Fonts[2];
        float w=f->CalcTextSizeA(size,100000,0,t.c_str()).x;
        if(max>0&&w>max){size*=max/w;w=max;}
        auto a=pt(x-w*align,y);
        a.x=std::round(a.x);a.y=std::round(a.y);
        dl->AddText(f,size*s,a,alpha(c,fade),t.c_str());
        return w;
    }
    float paragraph(float x,float y,float size,Col c,const Text& t,float w,int limit=3,bool heavy=false)const{
        auto* f=font(heavy);
        while(size>14 && f->CalcTextSizeA(size,10000,w,t.c_str()).y>size*(limit+.25f))size-=.5f;
        auto p=pt(x,y);
        dl->AddText(f,size*s,p,alpha(c,fade),t.c_str(),nullptr,w*s);
        return f->CalcTextSizeA(size,10000,w,t.c_str()).y;
    }
    void box(float x,float y,float w,float h,Col c,float r=0)const{dl->AddRectFilled(pt(x,y),pt(x+w,y+h),alpha(c,fade),s*r);}
    void border(float x,float y,float w,float h,Col c,float r=0,float weight=1)const{
        dl->AddRect(pt(x,y),pt(x+w,y+h),alpha(c,fade),s*r,0,std::max(1.f,s*weight));
    }
    void grad(float x,float y,float w,float h,Col l,Col r)const{
        l=alpha(l,fade);r=alpha(r,fade);
        dl->AddRectFilledMultiColor(pt(x,y),pt(x+w,y+h),l,r,r,l);
    }
    void ln(float x,float y,float a,float b,Col c,float weight=1)const{dl->AddLine(pt(x,y),pt(a,b),alpha(c,fade),std::max(1.f,s*weight));}
    void dot(float x,float y,float r,Col c)const{dl->AddCircleFilled(pt(x,y),s*r,alpha(c,fade),32);}
    void arc(float x,float y,float r,float a,float b,Col c,float thick=1)const{
        dl->PathArcTo(pt(x,y),s*r,a,b,40);dl->PathStroke(alpha(c,fade),0,std::max(.9f,s*thick));
    }
    void slash(float x,float y,float w,float h,float dx,Col c)const{
        dl->AddQuadFilled(pt(x+dx,y),pt(x+dx+w,y),pt(x+w,y+h),pt(x,y+h),alpha(c,fade));
    }
    void tick(float x,float y,float r,Col c)const{
        ln(x-r*.57f,y,x-r*.12f,y+r*.42f,c,r*.21f);
        ln(x-r*.18f,y+r*.42f,x+r*.57f,y-r*.43f,c,r*.21f);
    }
    void lock(float x,float y,float r,Col c)const{
        arc(x,y-r*.17f,.44f*r,3.14159f,6.28318f,c,2);
        box(x-.66f*r,y-.18f*r,r*1.32f,.92f*r,c,2.f);
        dot(x,y+.22f*r,.13f*r,ink);
    }
    void trophy(float x,float y,float r,Col c)const{
        dl->AddQuadFilled(pt(x-r*.57f,y-r*.71f),pt(x+r*.57f,y-r*.71f),
                          pt(x+r*.38f,y+r*.03f),pt(x-r*.38f,y+r*.03f),alpha(c,fade));
        dot(x,y-r*.04f,r*.39f,c);
        for(int sign:{1,-1}){
            ln(x+sign*r*.48f,y-r*.53f,x+sign*r*.81f,y-r*.53f,c,r*.14f);
            ln(x+sign*r*.81f,y-r*.54f,x+sign*r*.73f,y-r*.07f,c,r*.14f);
            ln(x+sign*r*.73f,y-r*.07f,x+sign*r*.29f,y+r*.15f,c,r*.14f);
        }
        box(x-r*.085f,y+r*.26f,r*.17f,r*.39f,c);box(x-r*.43f,y+r*.63f,r*.86f,r*.14f,c);
    }
    void art(uint32_t image,float x,float y,float side,float visibility=1)const{
        auto id=icon(image);
        if(id)dl->AddImageRounded(reinterpret_cast<ImTextureID>(id),pt(x,y),pt(x+side,y+side),{0,0},{1,1},
                                  alpha(IM_COL32_WHITE,fade*visibility),s*side*.08f);
        else trophy(x+side*.5f,y+side*.5f,side*.35f,gray);
    }
    bool over(float x,float y,float w,float h)const{
        auto m=io.MousePos;auto a=pt(x,y),b=pt(x+w,y+h);
        return m.x>=a.x&&m.y>=a.y&&m.x<b.x&&m.y<b.y;
    }
    bool click(float x,float y,float w,float h)const{return over(x,y,w,h)&&ImGui::IsMouseClicked(0);}
    float hint(float x,float y,const char* key,const char* caption)const{
        float w=std::max(35.f,measure(16,key)+22);
        box(x,y,w,30,IM_COL32(44,63,59,240),5);border(x,y,w,30,IM_COL32(140,167,155,100),5);
        text(x+w*.5f,y+6,16,ice,key,true,0,.5f);
        return w+12+text(x+w+12,y+4,20,gray,caption,false);
    }
};

struct Gallery {
    Page last=Page::Closed;
    std::vector<Award> all;
    std::vector<size_t> visible;
    std::deque<uint16_t> earned;
    int tab=0,selected=0,top=0,lang=-1;
    unsigned points=0,total=0,count=0;
    u64 entered=0,picked=0,toast=0,warning=0,busy=0,repeat=0;
    int tip=-1;uint16_t prev=0;bool yes=false,pad=false;
    static constexpr int rows=6;
    void filter(){
        visible.clear();
        for(size_t i=0;i<all.size();++i) if(!tab||bool(all[i].unlocked)==(tab==1))visible.push_back(i);
        if(tab==1)std::stable_sort(visible.begin(),visible.end(),[&](size_t a,size_t b){return all[a].unlocked>all[b].unlocked;});
        top=selected=0;picked=GetTickCount64();
    }
    void load(){
        lang=photo::locale_id;
        all=xam::GammaLocalizedAwards(lang);
        points=total=count=0;
        for(auto& a:all){
            if(auto t=Translation(a.id,lang);t.name){a.name=t.name;a.locked_description=t.goal;}
            a.name=readable(a.name);
            a.locked_description=readable(a.locked_description.empty()?a.description:a.locked_description);
            if(a.unlocked){points+=a.gamerscore;++count;}
            total+=a.gamerscore;
        }
        filter();
        LOGR("GAMMA awards profile=%d language=%d unlocked=%u/%zu score=%u/%u",gamma_profiles::active,lang,count,all.size(),points,total);
    }
    void pick(int next){
        if(visible.empty())return;
        int n=std::clamp(next,0,int(visible.size())-1);
        if(n==selected)return;
        selected=n;picked=GetTickCount64();
        top=std::clamp(top,selected-rows+1,selected);
    }
    void choose(int target){
        if(tab!=target){tab=target;filter();}
    }
    void confirm(){
        if(!yes){change(Page::Closed);return;}
        if(!kernel::RequestSaveSafeExit(&requestWindowClose)){busy=GetTickCount64()+2700;yes=false;return;}
        LOGR("GAMMA exit confirmed through menu");
        change(Page::Closed);
    }
    void key(unsigned key){
        if(page==Page::Closed)return;
        if(key==VK_ESCAPE||key==VK_BACK||key==VK_F6){
            change(Page::Closed);return;
        }
        if(page==Page::Quit){
            if(key==VK_LEFT||key==VK_RIGHT||key==VK_TAB||key==VK_UP||key==VK_DOWN)yes=!yes;
            if(key==VK_RETURN||key==VK_SPACE)confirm();
            return;
        }
        switch(key){
        case VK_UP:case 'W':pick(selected-1);break;
        case VK_DOWN:case 'S':pick(selected+1);break;
        case VK_PRIOR:pick(selected-rows);break;
        case VK_NEXT:pick(selected+rows);break;
        case VK_HOME:pick(0);break;
        case VK_END:pick(int(visible.size())-1);break;
        case VK_LEFT:case 'A':case 'Q':choose((tab+2)%3);break;
        case VK_RIGHT:case 'D':case 'E':case VK_TAB:choose((tab+1)%3);break;
        case '1':case '2':case '3':choose(key-'1');break;
        }
    }
    void controls(bool first,u64 now){
        std::deque<unsigned> act;
        {std::lock_guard lock(queueLock);act.swap(commands);}
        if(!act.empty())pad=false;
        for(auto k:act)key(k);
        if(!Active())return;
        const auto w=static_cast<HWND>(app::Window());
        if(!w||GetForegroundWindow()!=w){prev=0xffff;return;}
        auto state=input::Poll(0);
        uint16_t b=state.buttons;
        b|=state.ly>17500?input::kDpadUp:state.ly<-17500?input::kDpadDown:0;
        b|=state.lx>17500?input::kDpadRight:state.lx<-17500?input::kDpadLeft:0;
        if(first){prev=b;repeat=now+430;pad=!GammaUseKeys();return;}
        unsigned down=b&~prev;prev=b;
        if(down){repeat=now+430;pad=true;}
        else if(now>repeat && page==Page::Collection){down=b&3;repeat=now+102;}
        // The first match wins when several buttons arrive in one report.
        static constexpr struct {unsigned buttons,key;} bindings[]={
            {input::kStart|input::kB,VK_ESCAPE},{input::kA,VK_RETURN},{input::kDpadUp,VK_UP},{input::kDpadDown,VK_DOWN},
            {input::kDpadLeft|input::kLeftShoulder,VK_LEFT},{input::kDpadRight|input::kRightShoulder,VK_RIGHT}};
        for(const auto& binding:bindings)if(down&binding.buttons){key(binding.key);break;}
    }
    void header(Canvas& c,u64 now){
        const Text head=nameText();
        const float k=ease(float(now-entered)/430.f);
        c.slash(84,58,8,63,16,acid);c.slash(98,58,3,63,16,alpha(acid,.48f));
        c.text(138,47,63,ice,head,true,725);
        c.text(143,123,18,gray,Text(tr("PROFILE","ПРОФИЛЬ","PERFIL","PERFIL","PROFIL"))+"  "+two(gamma_profiles::active));
        const auto earnedN=num(count)+" / "+num(unsigned(all.size()));
        c.text(958,64,18,gray,tr("UNLOCKED","ОТКРЫТО","OBTENIDOS","DESBLOQUEADAS","DÉBLOQUÉS"));
        c.text(958,84,38,ice,earnedN);
        c.text(1514,64,18,gray,tr("TOTAL POINTS","ОЧКИ","PUNTOS","PONTOS","POINTS"),true,344,1);
        const auto score=num(points)+" / "+num(total);
        float tw=c.text(1514,84,38,gold,score,true,298,1);
        c.trophy(1491-tw,105,14,gold);
        c.box(958,139,554,5,IM_COL32(143,183,164,50),2);
        if(count&&!all.empty())c.box(958,139,554*k*float(count)/all.size(),5,acid,2);
        const char* names[]={tr("All","Все","Todos","Todas","Tous"),
             tr("Unlocked","Открытые","Obtenidos","Desbloqueadas","Débloqués"),
             tr("Locked","Закрытые","Bloqueados","Bloqueadas","Verrouillés")};
        for(int i=0;i<3;i++){
            const float x=85+272*i;
            const bool hot=c.over(x,174,263,58);
            if(hot&&ImGui::IsMouseClicked(0)){pad=false;choose(i);}
            const bool chosen=i==tab;
            if(chosen||hot)c.grad(x,177,260,52,alpha(acid,chosen?.13f:.07f),alpha(acid,.008f));
            float w=c.text(x+17,187,25,chosen?acid:(hot?ice:gray),names[i],true,176);
            c.text(x+33+w,192,18,chosen?acid:gray,num(unsigned(i==0?all.size():i==1?count:all.size()-count)),true,38);
            c.box(x,228,260,chosen?3.f:1.f,chosen?acid:rule);
        }
    }
    void list(Canvas& c){
        if(visible.empty()){
            c.trophy(480,459,40,gray);
            c.text(480,527,30,ice,all.empty()?tr("Catalogue unavailable","Каталог недоступен","Catálogo no disponible","Catálogo indisponível","Catalogue indisponible"):
                tab==1?tr("Your first achievement awaits","Здесь появится твоя первая награда","Tu primer logro te espera","Sua primeira conquista espera por você","Votre premier succès vous attend"):
                       tr("All achievements unlocked","Все достижения открыты","Todos los logros obtenidos","Todas as conquistas desbloqueadas","Tous les succès sont débloqués"),true,695,.5f);
            return;
        }
        const int n=int(visible.size());
        for(int i=0;i<rows&&i+top<n;i++){
            const float y=250+i*90.f;
            const auto& a=all[visible[i+top]];
            bool hover=c.over(85,y,806,84);
            if(hover&&ImGui::IsMouseClicked(0)){pad=false;pick(i+top);}
            bool focus=selected==i+top;
            c.grad(85,y,804,83,focus?IM_COL32(51,78,56,248):hover?IM_COL32(37,56,52,241):IM_COL32(21,34,32,220),
                   focus?IM_COL32(25,49,41,245):IM_COL32(10,22,22,202));
            if(focus){
                c.box(85,y,5,83,acid);
                c.border(85,y,804,83,alpha(acid,.42f));
                c.slash(872,y,5,15,7,acid);
            }
            c.art(a.image,106,y+10,63,a.unlocked||focus?1:.67f);
            c.text(194,y+10,27,focus?ice:a.unlocked?ice:IM_COL32(207,219,217,255),a.name,true,530);
            if(a.unlocked){
                c.tick(203,y+57,12,acid);
                c.text(224,y+46,19,acid,day(a.unlocked),false);
            }else{
                c.lock(203,y+55,10,gray);
                c.text(224,y+45,19,gray,tr("Locked","Закрыто","Bloqueado","Bloqueada","Verrouillé"),false);
            }
            c.text(856,y+27,24,a.unlocked?gold:gray,num(a.gamerscore)+" "+pts(),true,110,1);
        }
        if(n>rows){
            float len=533.f*rows/n,dy=(533-len)*top/(n-rows);
            c.box(903,250,3,533,rule);
            c.box(903,250+dy,3,len,acid);
            if(c.over(895,250,20,533)&&ImGui::IsMouseDown(0)){
                float t=(c.io.MousePos.y-c.pt(0,250).y)/(533*c.s);
                pick(int(std::round(t*(n-1))));
            }
        }
    }
    void details(Canvas& c,u64 now){
        constexpr float x=954,y=187,w=560,h=596,cx=1234,cy=383;
        c.grad(x,y,w,h,IM_COL32(18,34,33,226),IM_COL32(11,24,24,202));
        c.ln(x,y,x+w,y,rule);c.ln(x,y+h,x+w,y+h,rule);
        if(visible.empty()){
            c.trophy(cx,cy+81,72,alpha(tab==1?gray:gold,.64f));
            return;
        }
        const auto& a=all[visible[selected]];
        const Col tint=a.unlocked?gold:IM_COL32(144,186,174,255);
        float entry=ease(float(now>picked?now-picked:0)/240.f);
        c.text(988,215,19,tint,a.unlocked?tr("UNLOCKED","ОТКРЫТО","OBTENIDO","DESBLOQUEADA","DÉBLOQUÉ"):
            tr("LOCKED","ЗАКРЫТО","BLOQUEADO","BLOQUEADA","VERROUILLÉ"));
        c.text(1481,215,19,gray,two(selected+1)+"  /  "+two(unsigned(visible.size())),true,180,1);
        // Original badge in the centre of a segmented medal, at most 2x
        // its native 64px texture size in the 1600px virtual canvas.
        for(int i=0;i<12;i++){
            float r=152-i*6.f;
            c.dot(cx,cy,r,alpha(tint,.009f));
        }
        constexpr float pi=3.14159265f;
        for(int i=0;i<48;i++){
            float angle=(i-12)*(2*pi/48);
            float len=i%4==0?12.f:5.f;
            c.ln(cx+std::cos(angle)*116,cy+std::sin(angle)*116,
                 cx+std::cos(angle)*(116+len),cy+std::sin(angle)*(116+len),alpha(tint,i%4==0?.58f:.28f),1.75f);
        }
        c.arc(cx,cy,108,-pi*.92f,-pi*.08f,alpha(tint,.47f),1.5f);
        c.arc(cx,cy,108,.08f*pi,.92f*pi,alpha(tint,.47f),1.5f);
        c.arc(cx,cy,108,-pi*(1-entry+.07f),-pi*(.92f-entry),tint,3);
        c.arc(cx,cy,108,pi*(entry-.07f),pi*(entry+.08f),tint,3);
        float side=106+18*entry;
        c.box(cx-side*.5f-3,cy-side*.5f-3,side+6,side+6,alpha(tint,.71f),12);
        c.art(a.image,cx-side*.5f,cy-side*.5f,side);
        c.text(988,532,35,ice,a.name,true,490);
        c.paragraph(988,586,24,IM_COL32(205,219,215,255),a.locked_description,485,4);
        c.ln(988,708,1482,708,rule);
        c.trophy(1004,744,14,gold);
        c.text(1031,728,27,gold,num(a.gamerscore)+" "+pts());
        if(a.unlocked)c.text(1481,730,24,ice,day(a.unlocked),false,280,1);
        else c.lock(1463,742,16,gray);
    }

    void gallery(Canvas& c,u64 now){
        c.dl->AddRectFilledMultiColor({0,0},{c.width,c.height},IM_COL32(4,12,14,244),IM_COL32(7,19,21,199),
                            IM_COL32(3,10,13,238),IM_COL32(3,10,13,253));
        c.shift=-15*(1-ease(float(now-entered)/210));
        header(c,now);list(c);details(c,now);
        c.ln(85,814,1514,814,rule);
        float xx=85+c.hint(85,837,pad?"LB / RB":"Q / E",tr("Filter","Фильтр","Filtrar","Filtrar","Filtrer"))+49;
        c.hint(xx,837,pad?tr("D-pad","Крестовина","Cruceta","Direcional","Croix"):"W / S",tr("Select","Выбор","Seleccionar","Selecionar","Sélection"));
        const char* key=pad?"B":"Esc";
        const float xr=1514-c.measure(20,backText(),false)-std::max(35.f,c.measure(16,key)+22)-12;
        if(c.over(xr-14,826,1540-xr,52))c.box(xr-14,829,1528-xr,47,alpha(acid,.16f),6);
        c.hint(xr,837,key,backText());
        if(c.click(xr-14,826,1540-xr,52))change(Page::Closed);
    }
    void quit(Canvas& c,u64 now){
        c.dl->AddRectFilled({0,0},{c.width,c.height},IM_COL32(3,10,11,190));
        c.grad(398,275,804,350,IM_COL32(18,34,32,255),IM_COL32(10,21,23,255));
        c.box(398,275,804,3,acid);
        c.slash(443,321,7,40,11,acid);
        c.text(483,310,47,ice,Text(quitText())+"?",true,661);
        bool waiting=now<busy;
        c.paragraph(444,394,26,waiting?gold:gray,waiting?tr("Save in progress. Try again when it's finished.","Идёт сохранение. Дождись его завершения и попробуй снова.","Guardando. Vuelve a intentarlo cuando termine.","Salvando. Tente de novo quando terminar.","Sauvegarde en cours. Réessayez ensuite."):
            tr("Progress since the last save will be lost.","Прогресс после последнего сохранения будет потерян.","Se perderá el progreso desde el último guardado.","O progresso desde o último salvamento será perdido.","La progression depuis la dernière sauvegarde sera perdue."),690);
        for(int i=0;i<2;++i){
            float x=444+i*365;
            bool over=c.over(x,511,344,67);
            if(over&&ImGui::IsMouseClicked(0)){yes=i==1;confirm();return;}
            bool selected=i==int(yes);
            Col col=i?gold:acid;
            c.box(x,511,344,67,selected?col:over?alpha(col,.25f):IM_COL32(33,50,49,255),4);
            c.text(x+172,528,27,selected?ink:ice,i?quitText():tr("Cancel","Отмена","Cancelar","Cancelar","Annuler"),true,302,.5f);
        }
    }
    void toastCard(Canvas& c,u64 now){
        if(!toast){
            if(earned.empty())return;
            toast=now;
        }
        auto it=std::find_if(all.begin(),all.end(),[&](const auto& a){return a.id==earned.front();});
        float t=float(now-toast)/1000.f;
        if(t>4.6f||it==all.end()){earned.pop_front();toast=0;return;}
        const float k=std::min(ease(t/.38f),ease((4.6f-t)/.4f));
        c.fade=k;c.shift=(1-k)*310;
        const auto& a=*it;
        float x=1540-531,y=56;
        c.box(x-5,y-3,541,121,IM_COL32(0,0,0,57),6);
        c.grad(x,y,531,115,IM_COL32(8,21,24,247),IM_COL32(17,38,34,248));
        c.box(x,y,5,115,acid);c.ln(x,y,x+531,y,alpha(acid,.47f));
        c.slash(x+508,y,10,27,11,acid);
        c.slash(x+498,y,4,27,11,alpha(acid,.5f));
        c.art(a.image,x+21,y+18,79);
        c.trophy(x+130,y+36,11,acid);
        c.text(x+150,y+24,18,acid,tr("ACHIEVEMENT UNLOCKED","ДОСТИЖЕНИЕ ОТКРЫТО","LOGRO OBTENIDO","CONQUISTA DESBLOQUEADA","SUCCÈS DÉBLOQUÉ"),true,251);
        c.text(x+501,y+22,21,gold,"+"+num(a.gamerscore)+" "+pts(),true,92,1);
        c.text(x+119,y+52,30,ice,a.name,true,386);
        c.box(x+119,y+97,382,3,rule);
        if(total)c.box(x+119,y+97,382*ease(t/.72f)*points/total,3,gold);
        if(t<.94f){
            c.dl->PushClipRect(c.pt(x,y),c.pt(x+531,y+115),true);
            c.slash(x-130+770*t,y,38,115,55,alpha(ice,.075f));
            c.dl->PopClipRect();
        }
    }
    void offline(Canvas& c,u64 now){
        if(tip<0 || now>=warning)return;
        auto t=tip==1?tr("The store is unavailable.","Магазин недоступен.","Tienda no disponible.","Loja indisponível.","Boutique indisponible."):
            tip==2?tr("Online invitations are unavailable.","Сетевые приглашения недоступны.","Invitaciones en línea no disponibles.","Convites online indisponíveis.","Invitations en ligne indisponibles."):
            tip==3?tr("Using your local profile.","Используется локальный профиль.","Perfil local en uso.","Perfil local em uso.","Profil local actif."):
            tip==4?tr("This device is unavailable.","Устройство недоступно.","Dispositivo no disponible.","Dispositivo indisponível.","Périphérique indisponible."):
                   tr("Online services are unavailable.","Сетевые службы недоступны.","Servicios en línea no disponibles.","Serviços online indisponíveis.","Services en ligne indisponibles.");
        float w=std::min(730.f,c.measure(22,t)+63);
        c.fade=ease(float(warning-now)/290);
        c.box(1540-w,57,w,66,IM_COL32(7,20,19,246),4);c.box(1540-w,57,4,66,gold);
        c.text(1568-w,76,22,ice,t,true,w-44);
    }
    void draw(Canvas& c,u64 now){
        // No arbitrary unlocks, including on profile load. Only game events
        // committed by the profile store can post a reward.
        auto recent=xam::TakeUnlocked();
        auto mode=page.load();
        const bool first=mode!=last;
        if(first){
            last=mode;entered=picked=now;yes=false;busy=0;tab=0;
            if(mode!=Page::Closed){LOGR("GAMMA overlay %s",mode==Page::Collection?"awards":"exit");}
            else LOGR("GAMMA overlay closed");
        }
        if(!recent.empty() || (mode==Page::Collection&&first) ||
           (lang!=photo::locale_id && (mode==Page::Collection||!earned.empty())))load();
        for(auto id:recent)earned.push_back(id);
        if(unsigned n=notice.exchange(0);n&&now>=warning){
            tip=int(n-1);warning=now+3100;
        }
        if(mode!=Page::Closed){
            controls(first,now);
            if(page.load()!=mode)return;
            if(mode==Page::Collection)gallery(c,now);
            else quit(c,now);
        }else if(!photo::Active()){
            if(!earned.empty())toastCard(c,now);
            else offline(c,now);
        }
    }
};
}
bool Active()noexcept{return page.load()!=Page::Closed;}
bool MuteInput()noexcept{return Active()||GetTickCount64()<muteUntil.load();}
void Reset(){change(Page::Closed);}
bool Message(uint32_t m,uintptr_t wp,intptr_t lp){
    if(m==WM_DESTROY||m==WM_CLOSE){if(Active())Reset();return false;}
    // Windows reports bare F10 as a system key on some keyboard layouts.
    if((m==WM_SYSKEYDOWN||m==WM_SYSKEYUP)&&wp==VK_F10&&!(uintptr_t(lp)&(1ull<<29)))
        m=m==WM_SYSKEYDOWN?WM_KEYDOWN:WM_KEYUP;
    if(m==WM_SYSKEYDOWN||m==WM_SYSKEYUP)return false;
    bool once=!(uintptr_t(lp)&(1ull<<30));
    if(!Active()){
        if(m==WM_KEYDOWN&&(wp==VK_F6||wp==VK_F10)&&once&&!photo::Active()&&ready){
            if(wp==VK_F6)GammaShowAwards();else GammaAskExit();
            return true;
        }
        return false;
    }
    if(m==WM_KEYDOWN){
        if(wp==VK_F10&&once&&page.load()==Page::Quit){Reset();return true;}
        if(once||wp==VK_DOWN||wp==VK_UP||wp==VK_NEXT||wp==VK_PRIOR)push(unsigned(wp));
        return true;
    }
    if(m==WM_RBUTTONDOWN)push(VK_ESCAPE);
    if(m==WM_MOUSEWHEEL){
        int delta=GET_WHEEL_DELTA_WPARAM(wp);
        if(delta&&page.load()==Page::Collection)
            for(int i=0;i<std::clamp(std::abs(delta)/WHEEL_DELTA,1,6);i++)push(delta>0?VK_UP:VK_DOWN);
    }
    // WM_KEYUP is also sent to the game's keyboard release handling.
    return m==WM_CHAR||(m>=WM_MOUSEFIRST&&m<=WM_MOUSELAST);
}
void Render(const Icon& icon){
    static Gallery ui;
    if(!ImGui::GetCurrentContext())return;
    Canvas c{icon};
    if(c.s<=0)return;
    const auto now=GetTickCount64();
    ready.store(true,std::memory_order_relaxed);
    // controlled exercise of the native input path
    ui.draw(c,now);
}
}
extern "C" void GammaShowAwards(){gamma_awards::open(gamma_awards::Page::Collection);}
extern "C" void GammaAskExit(){gamma_awards::open(gamma_awards::Page::Quit);}
extern "C" void GammaOfflineNotice(unsigned kind){gamma_awards::notice.store(std::min(kind,4u)+1);}
