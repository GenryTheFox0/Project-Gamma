namespace rex::input::mnk {
void SetMouseLookActive(bool);
bool IsMouseLookActive();
}
REX_EXTERN(sub_825B8270);
REX_EXTERN(sub_825B9D98);
REX_EXTERN(__imp__sub_8271D340);
REX_EXTERN(sub_8271AA60);
namespace gu {
struct Guest {
 PPCContext& ctx;uint8_t* mem;
 bool read(uint32_t a,uint8_t* p,size_t n)const{if(!readable(mem,a,n))return false;memcpy(p,addr(mem,a),n);return true;}
 std::optional<uint32_t> invoke(uint32_t fn,std::span<const uint32_t> args){
   if(ctx.r1.u32<0x20000 || ctx.r1.u32>=0xe0000000||args.size()>3||
      !readable(mem,ctx.r1.u32-4096,4096,true))return {};
   PPCContext child=ctx;child.r1.u64=ctx.r1.u32-1024;
   if(args.size()>0)child.r3.u64=args[0];
   if(args.size()>1)child.r4.u64=args[1];
   if(args.size()>2)child.r5.u64=args[2];
   const auto saved=ctx.fpscr.getcsr();
   switch(fn){
    case 0x825B8270:sub_825B8270(child,mem);break;
    case 0x825B9D98:sub_825B9D98(child,mem);break;
    case 0x8271D340:__imp__sub_8271D340(child,mem);break;
    case 0x8271AA60:sub_8271AA60(child,mem);break;
    default:return {};
   }
   ctx.fpscr.setcsr(saved);
   return child.r3.u32;
 }
 bool paint(uint32_t owner,std::span<const uint16_t> data){
   if(!owner||data.size()>255 || ctx.r1.u32<0x20000 ||ctx.r1.u32>=0xe0000000||!readable(mem,ctx.r1.u32-640,514,true))return false;
   auto p=ctx.r1.u32-640;
   for(auto ch:data){mem[p++]=uint8_t(ch>>8);mem[p++]=uint8_t(ch);}
   mem[p]=mem[p+1]=0;
   return invoke(0x8271D340,std::array<uint32_t,2>{owner,ctx.r1.u32-640}).has_value();
 }
 std::optional<bool> hidden(uint32_t o){
   const auto p=ctx.r1.u32-640;
   if(!o || !readable(mem,p,1,true)||word(mem,0x82ED42F8u)!=WidgetSymbol("Hidden"))return {};
   mem[p]=0xff;
   if(invoke(0x825B9D98,std::array<uint32_t,3>{o,WidgetSymbol("Hidden"),p})!=1||mem[p]>1)return {};
   return mem[p]!=0;
 }
};
}
namespace gu {
struct Settings {
 OriginalPcNativePageView page;
 unsigned cursor=0;
 int values[7]{};
 const wchar_t* file=nullptr;
 bool modified=false,failed=false;
 bool capture_before=false,mouse_open=false;
 void mouse(bool open){
    if(open==mouse_open)return;
    if(open){
        capture_before=rex::input::mnk::IsMouseLookActive();
        rex::input::mnk::SetMouseLookActive(false);
    }else{
        rex::input::mnk::SetMouseLookActive(capture_before);
    }
    gamma_mouse::enable(open);mouse_open=open;
 }
 uint32_t owner=0;
 static constexpr const wchar_t* names[]={L"Russian",L"Fullscreen",L"VideoMode",L"HighEffects",L"TargetFPS",L"AA",L"Sensitivity"};
 static constexpr int defaults[]={1,0,2,1,30,0,150};
 static constexpr int lo[]={0,0,0,0,30,0,25},hi[]={1,1,2,1,60,2,400};
 void load(){
   file=_wgetenv(L"GAMMA_PROFILE");cursor=0;modified=false;failed=false;owner=settingsOwner;
   for(int i=0;i<7;++i)values[i]=std::clamp(int(GetPrivateProfileIntW(L"PC",names[i],i==3?int(values[2]==2):defaults[i],file)),lo[i],hi[i]);
   values[4]=values[4]==60?60:30;
 }
 void edit(int dir){
    const auto i=cursor;int v=values[i]+(i==6?25:i==4?30:1)*dir;
    if(v<lo[i])v=hi[i];if(v>hi[i])v=lo[i];
    failed=!file||!WritePrivateProfileStringW(L"PC",names[i],std::to_wstring(v).c_str(),file);
    if(!failed){
       values[i]=v;
       bool immediate=i==6 && rex::cvar::SetFlagByName("mnk_sensitivity",std::to_string(v*.01));
       if(!immediate)modified=true;
       log("TRACE apply %u=%d live=%d\n",i,v,immediate);
    }
    log("TRACE setting %u=%d saved=%d\n",i,v,!failed);
 }
 std::string text(const char* en){
    if(ru())if(auto* t=translated(en))return *t;
    return en;
 }
 std::string value(int i){
    const int v=values[i];
    switch(i){
     case 0:return v?text("Russian"):"English";
     case 1:return text(v?"Fullscreen":"Windowed");
     case 2:return v==0?"720p":v==1?text("1080p Upscaled"):"1440p";
     case 3:return v?"1440p":"1080p";
     case 4:return text(v==60?"60 FPS (test)":"30 FPS");
     case 5:return v?(v==1?"FXAA":"FXAA +"):text("OFF");
     default:return std::to_string(v)+"%";
    }
 }
 PcMenuVisual frame(){
   PcMenuVisual f;f.count=7;
   constexpr const char* labels[]={"Interface language","Screen mode","Display mode","Effects","Frame rate","Anti-aliasing","Mouse sensitivity"};
   for(unsigned i=0;i<7;i++){
     f.labels[i]=(i==cursor?"> ":"  ")+text(labels[i]);f.values[i]=value(i);
     constexpr int advance[256]={
#include "widths.inc"
     };
     int width=0;for(unsigned char ch:f.labels[i])width+=advance[ch];
     int pad=std::clamp((778-width+advance[32]/2)/std::max(1,advance[32]),3,90);
     f.rows[i]=f.labels[i]+std::string(pad,' ')+f.values[i];
   }
   return f;
 }
};
thread_local Settings preferences;
}
extern "C" uint16_t GammaProcessUI(PPCContext& ctx,uint8_t* base,uint16_t b) {
 using namespace gu;
 if(onTitle && (b&0x1000) && GammaUseKeys())b=(b&~0x1000u)|0x0010u;
 static thread_local uint16_t prev=0;
 const uint16_t down=b&~prev;prev=b;
 static thread_local uint16_t captured=0;
 captured&=b;
 auto& state=preferences;
 gamma_mouse::Event mouse{};
 const bool clicked=state.page.Active()&&gamma_mouse::take(mouse);
 if(!down&&!clicked)return state.page.Active()?0:uint16_t(b&~captured);
 log("TRACE input %04x %.2f root=%08x thread=%lu\n",b,title_seconds(),settingsOwner,GetCurrentThreadId());
 if(!settingsOwner)return b&~captured;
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
   if(!(down&0x1000)||g.hidden(sel->object).value_or(true))return b&~captured;
   state.load();
 }
 captured|=b;
 auto find=[&](uint32_t p,uint32_t s){return ui.Find(p,s);};
 auto paint=[&](uint32_t o,const std::vector<uint16_t>& data){return g.paint(o,data);};
 auto hide=[&](uint32_t o,bool v){
   auto current=ReadOriginalPcTextHidden(o,read);if(!current)return false;
   return *current==v || (g.invoke(0x8271AA60,std::array<uint32_t,3>{o,uint32_t(v),1u}).has_value() &&
          ReadOriginalPcTextHidden(o,read)==v);
 };
 auto title=[&](const char* en){
   auto widget=ui.Find(storageRow,kTextChild);
   if(!widget||widget->object!=storageLabel)return;
   auto phrase=state.text(en);std::vector<uint16_t> chars;
   for(unsigned char c:phrase)chars.push_back(c);
   PaintOriginalPcTextIfChanged(storageLabel,chars,read,paint);
 };
 if(was&&(down&0x2010)){
   bool ok=state.page.RestoreOwned(read,paint,hide);
   if(ok){state.mouse(false);title("PC Settings");}
   log("TRACE return to original settings restored=%d\n",ok);
   return 0;
 }
 if(was){
    if(clicked){
       if(mouse.row<0)state.cursor=(int(state.cursor)+7+mouse.step)%7;
       else if(mouse.row<7){state.cursor=unsigned(mouse.row);state.edit(mouse.step);}
       log("TRACE pointer row=%d step=%d cursor=%u\n",mouse.row,mouse.step,state.cursor);
    }else if(down&1)state.cursor=(state.cursor+6)%7;
    else if(down&2)state.cursor=(state.cursor+1)%7;
    else if(down&4)state.edit(-1);
    else if(down&0x1008)state.edit(1);
 }
 if(state.page.Show(settingsOwner,state.frame(),read,find,paint,hide)){
   state.mouse(true);
#ifdef QA_MENU
   if(!was && std::getenv("GAMMA_QA_POINTER")){
      EnumWindows([](HWND window,LPARAM)->BOOL{
        DWORD pid=0;GetWindowThreadProcessId(window,&pid);
        RECT r{};
        if(pid!=GetCurrentProcessId() || GetWindow(window,GW_OWNER) ||
           !GetClientRect(window,&r) || r.right<800 || r.bottom<400)return TRUE;
        const auto scale=std::min(r.right/1280.,r.bottom/720.);
        const int x=r.right/2+int(scale*80),y=r.bottom/2+int(scale*218);
        PostMessageW(window,WM_LBUTTONDOWN,MK_LBUTTON,MAKELPARAM(x,y));
        PostMessageW(window,WM_LBUTTONUP,0,MAKELPARAM(x,y));
        PostMessageW(window,WM_MOUSEWHEEL,MAKEWPARAM(0,WHEEL_DELTA),0);
        log("TRACE pointer QA %dx%d x=%d y=%d\n",int(r.right),int(r.bottom),x,y);
        return FALSE;
      },0);
   }
#endif
   title(state.failed?"Failed to save":state.modified?"Restart to apply":"PC settings on restart");
   log("TRACE pc page active row=%u\n",state.cursor);
 }else{
   if(!state.page.Active())state.mouse(false);
   log("TRACE failed %s slot=%zu\n",state.page.LastFailure(),state.page.LastFailureSlot());
 }
 return 0;
}
