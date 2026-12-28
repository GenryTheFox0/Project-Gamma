// Optional, local to the enabled transformation pack. The game mix stays independent.
#include <mmsystem.h>
#pragma comment(lib,"winmm.lib")
namespace gamma_fury {
void sound(bool recovery) {
    if(std::getenv("GAMMA_QA_MUTE")&&!qa())return;
    const auto folder=gamma_paths::home()/L"Mods/Crimson_HD/game/F7";
    const auto filename=folder/(recovery?L"Recover.wav":L"Surge.wav");
    gamma_mods::Pin parent(folder,true);
    if(!parent)return;
    gamma_mods::Pin wav(filename,false);
    LARGE_INTEGER size{};
    unsigned char hdr[12]{};
    DWORD got=0;
    if(!wav||!GetFileSizeEx(wav.get(),&size)||size.QuadPart<44||size.QuadPart>(2ll<<20)
        ||!ReadFile(wav.get(),hdr,12,&got,nullptr)||got!=12||std::memcmp(hdr,"RIFF",4)
        ||std::memcmp(hdr+8,"WAVE",4))return;
    if(std::getenv("GAMMA_QA_MUTE")){
        std::fprintf(stderr,"FURY local WAV ready recovery=%u bytes=%lld (muted)\n",unsigned(recovery),size.QuadPart);
        return;
    }
    if(GetPrivateProfileIntW(L"PC",L"CrimsonSound",1,gamma_pc::Profile())!=0)
        PlaySoundW(filename.c_str(),nullptr,SND_FILENAME|SND_ASYNC|SND_NODEFAULT);
}
}

