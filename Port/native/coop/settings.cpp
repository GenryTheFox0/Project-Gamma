// Host-owned GAMMA controls. Rendering and edits do not read or write any
// Xbox widget, stack pointer, virtual register, or save-game data.
#include "coop/settings.h"
#include "awards.h"
#include "coop/locales.h"
#include "coop/photo.h"
#include "pc_host.h"
#include "audio/xaudio2.h"
#include "core/input.h"
#include "app/app.h"
#include <windows.h>
#include "profiles.h"
#include "desktop_bindings.h"
#include "mouse.hpp"
#include <algorithm>
#include <atomic>
#include <array>
#include <cmath>
#include <cstdio>
#include <mutex>
#include <filesystem>
namespace gamma_menu {
namespace {
using photo::loc;
struct Item {const wchar_t* key;int def,lo,hi;const char* ru;const char* en;};
constexpr Item options[]={
    {L"UILanguage",1,0,4,"Интерфейс","Interface"},
    {L"GameLanguage",1,0,2,"Язык игры","Game language"},
    {L"Fullscreen",1,0,1,"Режим экрана","Display"},
    {L"VideoMode",1,0,7,"Разрешение","Resolution"},
    {L"TargetFPS",60,30,60,"Лимит кадров","Frame rate"},
    {L"Vsync",1,0,1,"Вертикальная синхронизация","Vertical sync"},
    {L"FilterMode",2,0,2,"Фильтрация текстур","Texture filtering"},
    {L"Sensitivity",150,25,400,"Чувствительность мыши","Mouse sensitivity"},
    {L"Volume",100,0,100,"Громкость игры","Game volume"},
    {L"SoundMode",0,0,3,"Вывод звука","Speakers"},
    {L"Profile",1,1,gamma_profiles::count,"Профиль","Profile"}
};
constexpr int N=int(std::size(options));
using Values=std::array<int,N>;
std::mutex mutex;

std::atomic<bool> fullscreen{true},sync{true};
std::atomic<uint32_t> rate{60},height{1080},af{16};
void video(const Values& v,bool change){
    const bool old=fullscreen.exchange(v[2]!=0);
    constexpr uint32_t heights[]={720,1080,1440,540,480,360,600,768};
    const auto prev=height.exchange(heights[v[3]]);
    rate.store(v[4]);sync.store(v[5]!=0);
    af.store(v[6]==0?0:v[6]==1?4:16);
    if(change&&(old!=fullscreen.load()||(!fullscreen.load()&&prev!=height.load())))app::ApplyDisplay();
}
std::atomic<float> gain{1.f};
std::atomic<ULONGLONG> request{0};
Values val{},session{};
gamma_keys::Keys bindings{};
constexpr int order[]={5,4,6,3,7,0,1,2};
constexpr const char* names[]={"English","Русский","Español","Português (BR)","Français"};
Values read(){
    Values row{};
    int ru=GetPrivateProfileIntW(L"PC",L"Russian",1,gamma_pc::Profile())?1:0;
    for(int j=0;j<N;++j){
        auto& i=options[j];
        row[j]=std::clamp(int(GetPrivateProfileIntW(L"PC",i.key,j<2?ru:i.def,gamma_pc::Profile())),i.lo,i.hi);
    }
    row[4]=(row[4]==60?60:30);
    return row;
}
void apply(const Values& v){
    photo::locale_id=v[0];
    gamma_pc::Sensitivity(v[7]);
    gain.store(float(v[8])*.01f);
    audio::SetOutputMode(uint32_t(v[9]));
}
void edit(int i,int dir){
    if(i<0||i>=N)return;

    const auto& it=options[i];
    int v=val[i]+dir*(i==4?30:i==7?25:i==8?5:1);
    if(i==3){
        auto k=std::find(std::begin(order),std::end(order),val[i])-std::begin(order);
        v=order[(k+dir+8)%8];
    }
    if(i==7||i==8)v=std::clamp(v,it.lo,it.hi);
    else if(v>it.hi)v=it.lo;else if(v<it.lo)v=it.hi;
    val[i]=v;

}
bool save(){
    using namespace std;
    namespace fs=std::filesystem;
    fs::path file=gamma_pc::Profile(),tmp=file;
    tmp+=L".g4-"+to_wstring(GetCurrentProcessId())+L"-"+to_wstring(GetTickCount64())+L".tmp";
    if(!CopyFileW(file.c_str(),tmp.c_str(),TRUE)){
        if(GetLastError()!=ERROR_FILE_NOT_FOUND)return false;
        HANDLE f=CreateFileW(tmp.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
        if(f==INVALID_HANDLE_VALUE)return false;
        CloseHandle(f);
    }
    bool ok=true;
    for(int j=0;j<N;++j)
        ok=ok&&WritePrivateProfileStringW(L"PC",options[j].key,to_wstring(val[j]).c_str(),tmp.c_str());
    for(int j=0;j<gamma_keys::count;++j)
        ok=ok&&WritePrivateProfileStringW(L"Controls",gamma_keys::actions[j].name,to_wstring(bindings[j]).c_str(),tmp.c_str());
    ok=ok&&WritePrivateProfileStringW(L"PC",L"Russian",val[1]==1?L"1":L"0",tmp.c_str());
    WritePrivateProfileStringW(nullptr,nullptr,nullptr,tmp.c_str());
    if(!ok||!MoveFileExW(tmp.c_str(),file.c_str(),MOVEFILE_REPLACE_EXISTING|MOVEFILE_WRITE_THROUGH)){
        DeleteFileW(tmp.c_str());return false;
    }
    WritePrivateProfileStringW(nullptr,nullptr,nullptr,file.c_str());
    return true;
}
bool commit(const Values& old,const gamma_keys::Keys& before){
    if(!save()){val=old;bindings=before;return false;}
    apply(val);video(val,true);
    gamma_keys::apply(bindings);
    return true;
}
}
bool Visible(){return gamma_mouse::active();}
bool MuteInput(){return gamma_awards::MuteInput();}
float AudioGain(){return gain.load(std::memory_order_relaxed);}
void Init(){
    gamma_keys::load(gamma_pc::Profile());
    bindings=gamma_keys::values();
    val=session=read();
    apply(val);video(val,false);
}
bool Fullscreen(){return fullscreen.load();}
uint32_t Height(){return height.load();}
uint32_t Filter(){return af.load();}
uint32_t Fps(){return rate.load();}
bool Sync(){return sync.load();}
void ToggleWindow(){
    std::lock_guard g(mutex);
    auto old=val; val[2]=!val[2];
    commit(old,bindings);
}
bool Step(int index,int dir){
    std::lock_guard g(mutex);
    if(index<0||index>=N||!dir)return false;
    auto old=val;
    edit(index,dir);
    return commit(old,bindings);
}
bool SelectProfile(int id){
    if(id<1||id>gamma_profiles::count)return false;
    std::lock_guard g(mutex);auto old=val;val[10]=id;
    return commit(old,bindings);
}
bool Bind(int index,unsigned key){
    if(index<0||index>=gamma_keys::count||!gamma_keys::valid(key))return false;
    std::lock_guard g(mutex);
    auto old=bindings;
    for(int j=0;j<gamma_keys::count;++j)if(bindings[j]==key){bindings[j]=old[index];break;}
    bindings[index]=key;
    return commit(val,old);
}
bool RestoreKeys(){
    std::lock_guard g(mutex);auto old=bindings;
    bindings=gamma_keys::defaults();return commit(val,old);
}
bool Restart(){std::lock_guard g(mutex);return val[1]!=session[1]||val[10]!=session[10];}
std::array<int,11> Read(){std::lock_guard g(mutex);return val;}
bool Key(uint32_t msg,uintptr_t wp,intptr_t lp){
    if(gamma_keys::capture(msg,wp,lp))return true;
    if(msg==WM_KEYDOWN&&wp==VK_F2&&!photo::Active()){
        if(!(uintptr_t(lp)&(1ull<<30)))request=GetTickCount64()+240;
        return true;
    }
    return false;
}
bool TakeRequest(){return request.exchange(0)>GetTickCount64();}
}
