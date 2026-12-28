#include "gpu/backend.h"
#include <cwchar>
namespace gamma_render {
struct Choice {app::Renderer api;const wchar_t* key;const char* label;};
constexpr Choice choices[]={
/* PC_BACKENDS */
};
static int initial=0;
static std::atomic<int> selected{0};
static const wchar_t* settingsPath=nullptr;
static bool available[std::size(choices)]{};
app::Renderer boot(const wchar_t* profile,bool testing,app::Renderer testApi) {
    settingsPath=profile;
    wchar_t text[48]{};
    const bool saved=GetPrivateProfileStringW(L"PC",L"GraphicsAPI",L"",text,unsigned(std::size(text)),profile)!=0;
    int target=0;
    for(int i=0;i<int(std::size(choices));i++){
        const auto& c=choices[i];
        if(testing&&!saved ? testApi==c.api : _wcsicmp(text,c.key)==0)target=i;
        available[i]=gpu::Renderer(c.api)==c.api && gpu::Supported(c.api);
    }
    if(!available[target]){
        LOGR("PC renderer: %s unavailable, selecting a supported renderer",choices[target].label);
        for(int i=0;i<int(std::size(choices));i++)if(available[i]){target=i;break;}
    }
    initial=target;selected=target;
    LOGR("PC renderer: selected %s, restart to apply changes",choices[target].label);
    return choices[target].api;
}
const char* selection(){return choices[selected.load()].label;}
bool pending(){return selected.load()!=initial;}
bool cycle(int dir){
    if(!settingsPath)return false;
    int a=selected.load();
    constexpr int n=int(std::size(choices));
    for(int j=0;j<n;++j){
        a=(a+(dir<0?n-1:1))%n;
        if(!available[a])continue;
        if(a==selected.load())return true;
        if(!WritePrivateProfileStringW(L"PC",L"GraphicsAPI",choices[a].key,settingsPath))return false;
        selected=a;
        return true;
    }
    return false;
}
}
