// The USA SinglePlayer state owns three visible UIWidget_TextTitle rows.
// Add two children to the same parent and use the original BigTitleFocus_b
// script for the highlight, selector and sound. No host drawing or polling.
#include <bit>
#include <cmath>
#include "frontend_pointer.hpp"
#include "awards.h"
extern "C" void GammaShowAwards();
extern "C" void GammaAskExit();
extern "C" void sub_825BDEE0(PPCContext&,uint8_t*);
extern "C" void sub_825BAC50(PPCContext&,uint8_t*);
extern "C" void sub_8271D2D8(PPCContext&,uint8_t*);
extern "C" void sub_8271F928(PPCContext&,uint8_t*);

namespace gu {
namespace frontend {
constexpr uint32_t label=WidgetSymbol("MenuTextTitle");
constexpr uint32_t marker=WidgetSymbol("WidgetSelector");
constexpr uint32_t single=WidgetSymbol("SinglePlayer");
constexpr std::array<uint32_t,5> names{
    WidgetSymbol("AnimTextTitle"),WidgetSymbol("ExtrasChoice"),WidgetSymbol("SettingsChoice"),
    WidgetSymbol("NativePC_AwardsChoice"),WidgetSymbol("NativePC_ExitChoice")};
constexpr const char* captions[]={"Story","Extras","Settings","Awards","Exit"};
inline bool trace(){
    static const bool enabled=[](){auto s=std::getenv("GAMMA_QA_FRONTEND");return s && *s=='1';}();
    return enabled;
}
struct Row {
    OriginalPcOwnerWitness owner{},text{},selector{};
    uint32_t object()const{return owner.id.object;}
    template<class Read> bool valid(Read& read)const{
        return object() && OriginalPcOwnerStillOwned(owner,read) &&
            OriginalPcOwnerStillOwned(text,read) && OriginalPcOwnerStillOwned(selector,read);
    }
};
struct Menu {
    OriginalPcOwnerWitness root{};
    std::array<Row,5> rows{};
    gamma_front_pointer::Navigation nav;
    int logged=-1;
    bool active=false,mutating=false,mouseOpen=false,previousLook=false;
    uint32_t lastState=UINT32_MAX;
    ULONGLONG retry=0;
    uint32_t object()const{return root.id.object;}
    void mouse(bool open){
        if(open==mouseOpen)return;
        if(open){
            previousLook=gamma_pc::IsMouseLookActive();
            gamma_pc::SetMouseLookActive(false);
        }else{
            gamma_front_pointer::enable(false);
            gamma_pc::SetMouseLookActive(previousLook);
        }
        mouseOpen=open;
    }
    void logFocus(int index){
        if(index<0 || index==logged)return;
        if(trace())LOGR("GAMMA frontend focus %d %s root=%08X row=%08X",
                        index+1,captions[index],object(),rows[index].object());
        logged=index;
    }
};
static thread_local Menu menu;

// The XEX recompiler preserves the complete argument register file on entry.
// Use scratch above the copied context's stack so nested EoR calls cannot
// overwrite the matrix or method/argument signature.
struct Caller {
    Guest& g;
    uint32_t stack;
    explicit Caller(Guest& data):g(data),stack(uint32_t(g.ctx.r[1])){
        if(stack<0x20000u || stack>=0xe0000000u || (stack&15u) ||
           !readable(g.mem,stack-0x8000,0x8000,true))stack=0;
    }
    std::optional<uint32_t> call(Entry* entry,std::span<const uint32_t> args,
                                 std::optional<double> scalar={}){
        if(!stack || args.size()>6)return {};
        PPCContext child=g.ctx;
        child.r[1]=stack-1024;
        if(scalar)child.f[1]=*scalar;
        for(size_t i=0;i<args.size();++i)child.r[i+3]=args[i];
        const auto saved=_mm_getcsr();
        entry(child,g.mem);
        _mm_setcsr(saved);
        return uint32_t(child.r[3]);
    }
    std::optional<uint32_t> operator()(uint32_t fn,std::span<const uint32_t> args){
        if(fn==0x825BDEE0u && args.size()==6)return call(sub_825BDEE0,args);
        return g.invoke(fn,args);
    }
    bool focus(const Row& row,bool selected,auto& read){
        if(!stack || !row.valid(read))return false;
        // 825BAC50 builds and releases the native argument list. For the
        // 'b' signature 82645770 consumes the least significant byte of r7.
        constexpr char method[]="BigTitleFocus";
        const uint32_t p=stack-640u;
        std::memcpy(g.mem+p,method,sizeof(method));
        std::memcpy(g.mem+p+32,"b",2);
        const auto done=call(sub_825BAC50,std::array<uint32_t,5>{
            row.object(),menu.object(),p,p+32,uint32_t(selected)});
        if(done!=1 || !row.valid(read))return false;
        // The bare template's model has no authored selector material and
        // draws a white quad. Keep the genuine highlighted text style and
        // its animation. Hide only that quad through the model's setter.
        if(selected && (row.owner.id.symbol==names[3] || row.owner.id.symbol==names[4])){
            if(!g.invoke(0x8271AA60u,std::array<uint32_t,3>{row.selector.id.object,1u,1u})
               || !row.valid(read))return false;
        }
        return true;
    }
    bool visible(const Row& row,bool show,auto& read){
        if(!row.valid(read))return false;
        auto obj=row.text.id.object;
        auto hidden=ReadOriginalPcTextHidden(obj,read);
        return hidden && (*hidden==!show ||
            (g.invoke(0x8271AA60u,std::array<uint32_t,3>{obj,uint32_t(!show),1}).has_value() &&
             row.valid(read) && ReadOriginalPcTextHidden(obj,read)==!show));
    }
    uint32_t orientation(int i,auto& read){
        if(!stack)return 0;
        // Use the same row spacing in a second column. The original bottom
        // panel fits only three lines between its animation and footer rule.
        auto p=stack-640u;
        for(unsigned j=0;j<16;++j){
            auto a=WidgetWord(menu.rows[2].object(),32+4*j,read);
            auto b=WidgetWord(menu.rows[1].object(),32+4*j,read);
            if(!a || !b)return 0;
            float value=std::bit_cast<float>(*a);
            if(j==12)value+=4.25f;
            if(j==13){
                const float step=std::bit_cast<float>(*b)-value;
                if(!std::isfinite(step) || std::abs(step)<0.001f || std::abs(step)>5.f)return 0;
                value+=step*(i==3?1.5f:0.5f);
            }
            if(!std::isfinite(value))return 0;
            const auto v=_byteswap_ulong(std::bit_cast<uint32_t>(value));
            std::memcpy(g.mem+p+4*j,&v,4);
        }
        return p;
    }
};

bool attach(int i,Caller& caller,auto& ui,auto& read){
    auto& row=menu.rows[i];
    if(row.valid(read))return true;
    row={};
    auto id=ui.Find(menu.object(),names[i]);
    if(!id && i>=3){
        const auto matrix=caller.orientation(i,read);
        if(!matrix)return false;
        id=ui.CreateFrontendRow(menu.object(),matrix,names[i]);
    }
    if(!id || id->definition!=kFrontendTitleRowDefinition)return false;
    auto txt=ui.Find(id->object,label);
    auto sel=ui.Find(id->object,marker);
    if(!txt || !sel || txt->definition!=kTextTemplate)return false;
    const auto r=CaptureOriginalPcOwner(*id,read);
    const auto t=CaptureOriginalPcOwner(*txt,read);
    const auto s=CaptureOriginalPcOwner(*sel,read);
    if(!r || !t || !s || t->vtable!=kOriginalPcTextVtable)return false;
    row={*r,*t,*s};
    return true;
}

bool present(Caller& caller,auto& read){
    for(int i:{3,4}){
        auto& row=menu.rows[i];
        if(!row.valid(read))return false;
        const auto text=uiText(i==3?native("Достижения","Achievements"):native("Выйти из игры","Exit game"));
        std::vector<uint16_t> chars;
        for(unsigned char c:text)chars.push_back(c);
        const auto obj=row.text.id.object;
        // UIWidget_FrontendMenu overrides UsePaging on its own children.
        // 8271D2D8(false) applies that same override to the new title text.
        if(WidgetWord(obj,372,read)!=1u &&
           (!caller.call(sub_8271D2D8,std::array<uint32_t,2>{obj,0u}) || !row.valid(read)))return false;
        auto paint=[&](uint32_t o,const auto& data){return caller.g.paint(o,data);};
        if(!PaintOriginalPcTextIfChanged(obj,chars,read,paint) ||
           !caller.visible(row,true,read))return false;
        // Hidden and opacity are separate EoR properties. The template is
        // initially transparent. The text alpha setter also refreshes the
        // renderer-owned text geometry via its original virtual dispatch.
        if(!caller.call(sub_8271F928,std::array<uint32_t,1>{obj},1.0) ||
           !row.valid(read) || WidgetWord(obj,180,read)!=0x3f800000u)return false;
        if(trace())LOGR("GAMMA frontend label %s alpha=%08X colorAlpha=%08X size=%.1f",
            captions[i],word(caller.g.mem,obj+180),word(caller.g.mem,obj+348),
            double(std::bit_cast<float>(word(caller.g.mem,obj+324))));
    }
    return true;
}

void leave(Caller& caller,auto& read){
    menu.mouse(false);
    if(!menu.active)return;
    if(trace())LOGR("GAMMA frontend leave root=%08X",menu.object());
    if(OriginalPcOwnerStillOwned(menu.root,read)){
        if(menu.nav.extra>=3)caller.focus(menu.rows[menu.nav.extra],false,read);
        for(int i:{3,4})caller.visible(menu.rows[i],false,read);
    }
    menu.active=false;menu.nav={};menu.logged=-1;
    menu.retry=0;menu.rows={};
}
} // namespace frontend

// setText can run during CreateInstance. Observe a stock label only, then
// wait until SinglePlayer is committed before touching the child list.
void watchFrontend(uint8_t* mem,uint32_t text){
    using namespace frontend;
    if(menu.mutating)return;
    auto read=[&](uint32_t a,uint8_t* out,size_t n){
        if(!readable(mem,a,n))return false;
        std::memcpy(out,mem+a,n);return true;
    };
    auto t=ReadOriginalWidget(text,read);
    if(!t || t->symbol!=label || t->definition!=kTextTemplate)return;
    auto row=ReadOriginalWidget(t->parent,read);
    if(!row || row->definition!=kFrontendTitleRowDefinition ||
       (row->symbol!=names[0] && row->symbol!=names[1] && row->symbol!=names[2]))return;
    auto root=ReadOriginalWidget(row->parent,read);
    if(!root || root->definition!=kFrontendTitleMenuDefinition)return;
    auto witness=CaptureOriginalPcOwner(*root,read);
    if(!witness || (menu.object()==root->object && menu.root.resource==witness->resource))return;
    if(trace())LOGR("GAMMA frontend observe root=%08X vt=%08X",root->object,witness->vtable);
    menu.mouse(false);menu={};menu.root=*witness;
}

bool frontendInput(PPCContext& ctx,uint8_t* mem,uint16_t& buttons,uint16_t down,
                   uint16_t& captured,int16_t& ly,int16_t* lx=nullptr){
    using namespace frontend;
    if(!menu.object() || menu.mutating)return false;
    Guest g{ctx,mem};
    auto read=[&](uint32_t a,uint8_t* p,size_t n){return g.read(a,p,n);};
    if(!OriginalPcOwnerStillOwned(menu.root,read)){
        if(menu.active && trace())LOGR("GAMMA frontend leave root=%08X retired",menu.object());
        menu.mouse(false);menu={};return false;
    }
    struct Guard {Guard(){menu.mutating=true;}~Guard(){menu.mutating=false;}} guard;
    Caller caller(g);
    const auto state=WidgetWord(menu.root.resource,24,read).value_or(0);
    const auto flags=WidgetWord(menu.object(),16,read).value_or(UINT32_MAX);
    if(trace() && state!=menu.lastState){
        LOGR("GAMMA frontend state=%08X flags=%08X root=%08X",state,flags,menu.object());
        menu.lastState=state;
    }
    if(state!=single || (flags&0x20000000u)){
        leave(caller,read);return false;
    }
    if(!caller.stack)return false;
    const auto now=GetTickCount64();
    if(!menu.active){
        if(now<menu.retry)return false;
        menu.retry=now+100;
        OriginalWidgetApi ui(read,caller,false);
        if(!ui.Verified())return false;
        for(int i=0;i<3;++i){
            if(!attach(i,caller,ui,read) ||
               ReadOriginalPcTextHidden(menu.rows[i].text.id.object,read)!=false)return false;
        }
        for(int i:{3,4}){
            if(!attach(i,caller,ui,read)){
                if(trace())LOGR("GAMMA frontend waiting for %s root=%08X",captions[i],menu.object());
                return false;
            }
        }
        if(!present(caller,read)){
            for(int i:{3,4})caller.visible(menu.rows[i],false,read);
            if(trace())LOGR("GAMMA frontend waiting for title labels root=%08X",menu.object());
            return false;
        }
        menu.active=true;
        menu.mouse(true);
        if(trace())LOGR("GAMMA frontend enter root=%08X awards=%08X exit=%08X",
                        menu.object(),menu.rows[3].object(),menu.rows[4].object());
    }
    int actual=-1;
    for(int i=0;i<5;++i){
        const auto& row=menu.rows[i];
        if(!row.valid(read) || ReadOriginalPcTextHidden(row.text.id.object,read)!=false){
            leave(caller,read);return false;
        }
        // The size in Main_Highlighted is 23.0 in the USA title, applied by
        // BigTitleFocus_b. Stock rows retain their native selector models.
        if(i<3 ? g.hidden(row.selector.id.object)==false :
           WidgetWord(row.text.id.object,324,read)==std::bit_cast<uint32_t>(23.0f)){
            if(actual!=-1){actual=-2;break;}
            actual=i;
        }
    }
    menu.logFocus(actual);
    const bool muted=gamma_awards::MuteInput();
    gamma_front_pointer::enable(!muted);
    if(muted){
        menu.nav.clearRequest();
        buttons=0;ly=0;if(lx)*lx=0;return true;
    }
    auto change=[&](int from,int next){
        if(!caller.focus(menu.rows[from],false,read))return false;
        if(!caller.focus(menu.rows[next],true,read)){
            caller.focus(menu.rows[from],true,read);return false;
        }
        return true;
    };
    auto open=[&](int old){
        gamma_front_pointer::enable(false);
        if(trace())LOGR("GAMMA frontend action %s",captions[old]);
        if(old==3)GammaShowAwards();else GammaAskExit();
    };
    int16_t unused=0;
    menu.nav.process(actual,buttons,down,captured,lx?*lx:unused,ly,now,change,open);
    return true;
}
} // namespace gu
