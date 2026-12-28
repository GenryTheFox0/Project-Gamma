#include "coop/settings.h"
extern "C" void sub_825B8270(PPCContext&,uint8_t*);
extern "C" void sub_825B9D98(PPCContext&,uint8_t*);
extern "C" void __imp__sub_8271D340(PPCContext&,uint8_t*);
extern "C" void sub_8271AA60(PPCContext&,uint8_t*);
namespace gu {
struct Guest {
 PPCContext& ctx;uint8_t* mem;
 // The original widget tree is walked on its owning game thread.
 // Cache page accessibility for this report, never a pointer across frames.
 mutable std::array<uint32_t,256> pages{};
 bool read(uint32_t a,uint8_t* p,size_t n)const{
   if(a<0x10000 || !n || uint64_t(a)+n>0x100000000ull)return false;
   if((a&4095)+n<=4096){
     uint32_t page=a>>12;
     auto& cached=pages[(page^(page>>8))&255];
     if(cached!=page){
        if(!readable(mem,a&~4095u,4096))return false;
        cached=page;
     }
   } else if(!readable(mem,a,n))return false;
   memcpy(p,addr(mem,a),n);return true;
 }
 std::optional<uint32_t> invoke(uint32_t fn,std::span<const uint32_t> args){
   if(uint32_t(ctx.r[1])<0x20000 || uint32_t(ctx.r[1])>=0xe0000000||args.size()>3||
      !readable(mem,uint32_t(ctx.r[1])-4096,4096,true))return {};
   PPCContext child=ctx;child.r[1]=uint32_t(ctx.r[1])-1024;
   if(args.size()>0)child.r[3]=args[0];
   if(args.size()>1)child.r[4]=args[1];
   if(args.size()>2)child.r[5]=args[2];
   const auto saved=_mm_getcsr();
   switch(fn){
    case 0x825B8270:sub_825B8270(child,mem);break;
    case 0x825B9D98:sub_825B9D98(child,mem);break;
    case 0x8271D340:__imp__sub_8271D340(child,mem);break;
    case 0x8271AA60:sub_8271AA60(child,mem);break;
    default:return {};
   }
   _mm_setcsr(saved);
   return uint32_t(child.r[3]);
 }
 bool paint(uint32_t owner,std::span<const uint16_t> data){
   if(!owner||data.size()>255 || uint32_t(ctx.r[1])<0x20000 ||uint32_t(ctx.r[1])>=0xe0000000||!readable(mem,uint32_t(ctx.r[1])-640,514,true))return false;
   auto p=uint32_t(ctx.r[1])-640;
   for(auto ch:data){mem[p++]=uint8_t(ch>>8);mem[p++]=uint8_t(ch);}
   mem[p]=mem[p+1]=0;
   return invoke(0x8271D340,std::array<uint32_t,2>{owner,uint32_t(ctx.r[1])-640}).has_value();
 }
 std::optional<bool> hidden(uint32_t o){
   const auto p=uint32_t(ctx.r[1])-640;
   if(!o || !readable(mem,p,1,true)||word(mem,0x82ED42F8u)!=WidgetSymbol("Hidden"))return {};
   mem[p]=0xff;
   if(invoke(0x825B9D98,std::array<uint32_t,3>{o,WidgetSymbol("Hidden"),p})!=1||mem[p]>1)return {};
   return mem[p]!=0;
 }
};
}
#include "pc_settings.inc"
#include "frontend_awards.inc"
extern "C" bool GammaTestMenuReady(){return gu::frontend::menu.active;}
extern "C" uint16_t GammaProcessUI(PPCContext& ctx,uint8_t* base,uint16_t b,int16_t& ly,int16_t& lx) {
 using namespace gu;
 static thread_local bool starting=false;
 if(!(b&0x1000))starting=false;
 if((b&0x1000) && GammaUseKeys() && onTitle.exchange(false))starting=true;
 if(b&0x0010)onTitle=false;
 if(starting)b=(b&~0x1000u)|0x0010u;
 static thread_local uint16_t prev=0;
 const uint16_t down=b&~prev;prev=b;
 static thread_local uint16_t captured=0;
 captured&=b;
 if(!preferences.page.Active() && frontendInput(ctx,base,b,down,captured,ly,&lx))return uint16_t(b&~captured);
 auto& state=preferences;
 gamma_mouse::Event mouse{};
 const bool clicked=state.page.Active()&&gamma_mouse::take(mouse);
 const int key=gamma_keys::received.exchange(0);
 const bool shortcut=gamma_menu::TakeRequest()&&settingsOwner;
 const bool dirty=state.page.Active() && (state.requestedRow>=0 || state.lastFocus==-2 ||
     (state.notice && GetTickCount64()>=state.until));
 if(!down&&!clicked&&!key&&!dirty&&!shortcut)
    return state.page.Active()?(gamma_keys::waiting>=0?0:b&3u):uint16_t(b&~captured);
 if(!settingsOwner){if(state.page.Active())state.drop();return b&~captured;}
 Guest g{ctx,base};
 auto read=[&](uint32_t a,uint8_t*p,size_t n){return g.read(a,p,n);};
 auto invoke=[&](uint32_t fn,std::span<const uint32_t> args){return g.invoke(fn,args);};
 const auto id=ReadOriginalWidget(settingsOwner,read);
 if(!id || (id->definition!=kFrontendSettingsDefinition && id->definition!=kSettingsDefinition)){
   settingsOwner=0;{state.page.Discard();state.mouse(false);}return b&~captured;
 }
 OriginalWidgetApi ui(read,invoke,true);
 auto entry=ui.Find(settingsOwner,WidgetSymbol("StorageOption"));
 auto sel=entry?ui.Find(entry->object,kSelectorChild):std::nullopt;
 if(!entry||entry->object!=storageRow||!sel){{state.page.Discard();state.mouse(false);}settingsOwner=0;return b&~captured;}
 if(state.page.Active()&&(state.owner!=settingsOwner||!state.page.OwnerStillLive(read))){state.page.Discard();state.mouse(false);}
 const bool was=state.page.Active();
 if(!was){
   if(down&0x2010){settingsOwner=0;return b&~captured;}
   if(!shortcut&&(!(down&0x1000)||g.hidden(sel->object).value_or(true)))return b&~captured;
   state.load();gamma_mouse::pauseStyle=(id->definition==kSettingsDefinition);
 }
 captured|=b;
 auto find=[&](uint32_t p,uint32_t s){return ui.Find(p,s);};
 auto paint=[&](uint32_t o,const std::vector<uint16_t>& data){return g.paint(o,data);};
 auto hide=[&](uint32_t o,bool v){
   auto current=ReadOriginalPcTextHidden(o,read);if(!current)return false;
   return *current==v || (g.invoke(0x8271AA60,std::array<uint32_t,3>{o,uint32_t(v),1u}).has_value() &&
          ReadOriginalPcTextHidden(o,read)==v);
 };
 auto title=[&](const std::string& phrase){
   auto widget=ui.Find(storageRow,kTextChild);
   if(!widget||widget->object!=storageLabel)return;
   std::vector<uint16_t> chars;
   for(unsigned char c:phrase)chars.push_back(c);
   PaintOriginalPcTextIfChanged(storageLabel,chars,read,paint);
 };
 if(state.notice && GetTickCount64()>=state.until)state.notice=0;
 int focus=state.focus(g,ui,sel->object);
 uint16_t nav=0;
 if(was&&gamma_keys::waiting>=0){
    int index=gamma_keys::waiting;
    if(!key&&!(down&0x2010))return 0;
    if(key==-2)state.notify(2);
    else if(key>0&&!gamma_menu::Bind(index,key))state.notify(1);
    gamma_keys::stop();gamma_pc::ClearKeys();
 }else if(was&&(down&0x2010 || (clicked&&mouse.row==-2))){
    if(state.confirm>=0){state.confirm=-1;title(state.footer());return 0;}
    bool ok=state.page.RestoreOwned(read,paint,hide);
    if(ok){state.mouse(false);title(uiText(native("Настройки ПК","PC settings")));}
    return 0;
 }else if(was){
    if(focus!=state.confirm)state.confirm=-1;
    if(down&0x0320 || shortcut){
        state.select(down&0x0100?-1:1);
    }else if(clicked){
        if(mouse.row==-1)nav=mouse.step<0?1:2;
        else if(mouse.row>=0&&mouse.row<=7){
            state.requestedRow=mouse.row;
            state.pendingStep=mouse.step;
        }
    }else if(down&3){
        state.requestedRow=-1;
        nav=down&3;
    }else if(down&0x100c){
        state.requestedRow=-1;
        state.act(focus,down&4?-1:1,(down&0x1000)!=0);
    }
    if(state.requestedRow>=0){
        if(focus<0 || focus==state.requestedRow){
            if(focus>=0)state.act(focus,state.pendingStep,true);
            state.requestedRow=-1;
        }else if(state.lastFocus==-2){
            state.lastFocus=focus;return 0;
        }else nav=focus>state.requestedRow?1:2;
    }
 }
 if(!was)nav=focus==7?1:0;
 if(nav){
    const int next=std::clamp(focus+(nav==1?-1:1),0,7);
    if(next==focus)state.requestedRow=-1;
    focus=next;state.confirm=-1;
 }
 state.lastFocus=nav?-2:focus;
 if(state.page.Show(settingsOwner,state.frame(focus),read,find,paint,hide)){
   state.mouse(true);
   title(state.footer());
   if(std::getenv("GAMMA_QA_PC_PAGE"))LOGR("PC page %d row=%d nav=%u",state.tab,focus,nav);
 }else{
   if(!state.page.Active())state.mouse(false);
   if(std::getenv("GAMMA_QA_MUTE"))LOGR("Native settings rejected %s slot=%zu",state.page.LastFailure(),state.page.LastFailureSlot());
 }
 return nav;
}
