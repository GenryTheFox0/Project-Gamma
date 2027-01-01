#include "profiles.h"
#include "paths.h"
#include "xam/hulk_6534_save_slot.h"
#include <windows.h>
#include <algorithm>
#include <array>
#include <atomic>
#include <mutex>
#include <optional>
#include <stdexcept>
namespace gamma_profiles {
namespace fs=std::filesystem;
namespace slot=hulk::xex6534::save_slot;
using Bytes=slot::Bytes;
namespace {
std::mutex guard;
std::atomic<unsigned> serial=0;
HANDLE gameLock=INVALID_HANDLE_VALUE;
fs::path location(){return gamma_paths::profile().parent_path();}
bool plain(const fs::path& p,bool directory){
    auto attrs=GetFileAttributesW(p.c_str());
    return attrs!=INVALID_FILE_ATTRIBUTES && !(attrs&FILE_ATTRIBUTE_REPARSE_POINT)
        && ((attrs&FILE_ATTRIBUTE_DIRECTORY)!=0)==directory;
}
bool requiresDir(const fs::path& p){
    if(!CreateDirectoryW(p.c_str(),nullptr)&&GetLastError()!=ERROR_ALREADY_EXISTS)return false;
    return plain(p,true);
}
fs::path home(){
    auto root=location()/L"Profiles";
    if(!requiresDir(root))throw std::runtime_error("Profiles folder unavailable");
    return root;
}
void requireProfile(int n){if(n<1||n>count)throw std::invalid_argument("save profile");}
fs::path recovery(int n){
    requireProfile(n);
    return home()/(L"History-"+std::to_wstring(n));
}
fs::path scratch(const fs::path& folder){
    return folder/(L".new-"+std::to_wstring(GetCurrentProcessId())+L"-"+std::to_wstring(GetTickCount64())+L"-"+std::to_wstring(++serial));
}
bool put(const fs::path& p,const Bytes& data){
    auto handle=CreateFileW(p.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
    if(handle==INVALID_HANDLE_VALUE)return false;
    DWORD wrote=0;
    bool ok=!data.empty()&&data.size()<=hulk::save::kLegacyProgressMaximum
        &&WriteFile(handle,data.data(),DWORD(data.size()),&wrote,nullptr)&&wrote==data.size()&&FlushFileBuffers(handle);
    CloseHandle(handle);
    return ok;
}
using History=std::array<fs::path,4>;
History history(const fs::path& dir){
    History files;
    for(int i=0;i<4;i++)files[i]=dir/(L"save-"+std::to_wstring(i)+L".sav");
    auto date=[](const fs::path& p){
        if(!plain(p,false))return fs::file_time_type::min();
        return fs::last_write_time(p);
    };
    std::sort(files.begin(),files.end(),[&](const auto& a,const auto& b){return date(a)>date(b);});
    return files;
}
std::optional<Bytes> payload(const fs::path& p){
    if(!plain(p,false))return {};
    try{
        auto bytes=slot::Read(p,hulk::save::kLegacyProgressMaximum);
        if(hulk::save::ValidOriginalUsaProgress(bytes.data(),bytes.size()))return bytes;
    }catch(...){}
    return {};
}
std::optional<Bytes> previous(int from){
    auto dir=recovery(from);if(!plain(dir,true))return {};
    auto current=Status(from)<0?std::optional<Bytes>{}:payload(slot::Payload(saves(from)));
    for(auto& file:history(dir)){
        auto saved=payload(file);
        if(saved&&saved!=current)return saved;
    }
    return {};
}
}
fs::path saves(int n){
    requireProfile(n);
    if(n==1)return gamma_paths::installed()?location()/L"Saves":location()/L"UserData/SavedGames";
    return home()/(L"Player-"+std::to_wstring(n));
}
int Status(int n) noexcept{
    try{
        auto dir=saves(n);
        if(!fs::exists(dir))return 0;
        if(!plain(dir,true))return -1;
        auto snap=slot::Inspect(dir);
        return snap.progress?1:0;
    }catch(...){return -1;}
}
void Backup() noexcept{
    try{
        std::lock_guard lock(guard);
        auto now=slot::Inspect(saves(active));
        if(!now.progress)return;
        auto dir=recovery(active);
        if(!requiresDir(dir))return;
        auto files=history(dir);
        if(payload(files.front())==now.progress)return;
        auto tmp=scratch(dir);
        if(!put(tmp,*now.progress))return;
        if(payload(tmp)!=now.progress)return;
        if(fs::exists(files.back())&&!plain(files.back(),false))return;
        MoveFileExW(tmp.c_str(),files.back().c_str(),MOVEFILE_REPLACE_EXISTING|MOVEFILE_WRITE_THROUGH);
    }catch(...){}
}
bool CanRecover(int from) noexcept{
    try{std::lock_guard lock(guard);return previous(from).has_value();}catch(...){return false;}
}
int Recover(int from) noexcept{
    try{
        std::lock_guard lock(guard);
        auto data=previous(from);
        if(!data)return 0;
        const auto meta=hulk::save::EncodeNativeMetadata(u"The Incredible Hulk\u2122");
        if(!meta)return 0;
        for(int n=2;n<=count;++n){
            if(n==from||n==active)continue;
            auto dest=saves(n);
            if(fs::exists(dest))continue;
            auto tmp=scratch(home());
            if(!fs::create_directory(tmp)||!fs::create_directory(tmp/L"Headers")||!fs::create_directory(tmp/L"HULK.SAV"))return 0;
            if(!put(slot::Payload(tmp),*data)||!put(slot::Header(tmp),*meta))return 0;
            auto staged=slot::Inspect(tmp);
            if(staged.progress!=data||staged.metadata!=meta)return 0;
            if(!MoveFileExW(tmp.c_str(),dest.c_str(),MOVEFILE_WRITE_THROUGH))return 0;
            return n;
        }
    }catch(...){}
    return 0;
}
bool Begin() noexcept{
    try{
        // A separate file lease protects the whole installation, covering
        // profile selection and copy operations as well as a running save.
        auto lock=location()/L".GammaPC-session.lock";
        gameLock=CreateFileW(lock.c_str(),GENERIC_READ|GENERIC_WRITE,0,nullptr,CREATE_NEW,
                              FILE_ATTRIBUTE_HIDDEN|FILE_FLAG_DELETE_ON_CLOSE|FILE_FLAG_OPEN_REPARSE_POINT,nullptr);
        if(gameLock==INVALID_HANDLE_VALUE)return false;
        int n=int(GetPrivateProfileIntW(L"PC",L"Profile",1,gamma_paths::profile().c_str()));
        active=std::clamp(n,1,count);
        auto dir=saves(active);
        if(!gamma_paths::installed()&&active==1&&!requiresDir(dir.parent_path()))return false;
        if(!requiresDir(dir))return false;
        if(Status(active)<0){
            // Preserve a damaged profile verbatim. Open verified older
            // progress in a fresh slot only with the player's confirmation.
            if(!CanRecover(active)||std::getenv("GAMMA_QA_MUTE"))return false;
            const bool ru=GetPrivateProfileIntW(L"PC",L"Russian",1,gamma_paths::profile().c_str())!=0;
            auto answer=MessageBoxW(nullptr,ru?L"Сохранение повреждено. Восстановить предыдущую копию в отдельный профиль? Исходный файл останется на месте.":L"The save is damaged. Recover the previous copy in a separate profile? The original file will be preserved.",L"Project GAMMA",MB_YESNO|MB_ICONWARNING|MB_DEFBUTTON2);
            if(answer!=IDYES)return false;
            int dest=Recover(active);
            if(!dest||!WritePrivateProfileStringW(L"PC",L"Profile",std::to_wstring(dest).c_str(),gamma_paths::profile().c_str()))return false;
            active=dest;
        }
        Backup();
        return true;
    }catch(...){return false;}
}
}
