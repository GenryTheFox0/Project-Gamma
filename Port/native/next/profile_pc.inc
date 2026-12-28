// File format is kept compatible with earlier PC profiles. A failed
// read never publishes partial settings; a failed write preserves the file.
using SettingsMap = decltype(g_settings);
std::filesystem::path SettingsFile(){
    return std::filesystem::path(DataDir()) / L"profile.bin";
}
constexpr uint32_t kMaxSettingBytes=0xfffu;
constexpr size_t kMaxProfileBytes=16u<<20;
uint32_t ReadSettings(const std::filesystem::path& path,SettingsMap& dst) {
    HANDLE raw=CreateFileW(path.c_str(),GENERIC_READ,FILE_SHARE_READ|FILE_SHARE_DELETE,nullptr,
                      OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL|FILE_FLAG_SEQUENTIAL_SCAN,nullptr);
    if(raw==INVALID_HANDLE_VALUE){
        const auto err=GetLastError();
        if(err==ERROR_FILE_NOT_FOUND||err==ERROR_PATH_NOT_FOUND){dst.clear();return ERROR_SUCCESS;}
        return err;
    }
    struct Close {HANDLE h;~Close(){::CloseHandle(h);}} guard{raw};
    LARGE_INTEGER size{};
    if(!GetFileSizeEx(raw,&size))return GetLastError();
    if(size.QuadPart<0||uint64_t(size.QuadPart)>kMaxProfileBytes)return ERROR_FILE_TOO_LARGE;
    std::vector<uint8_t> bytes(size_t(size.QuadPart));
    DWORD got=0;
    if(!bytes.empty()&&(!::ReadFile(raw,bytes.data(),DWORD(bytes.size()),&got,nullptr)||got!=bytes.size()))
        return ERROR_READ_FAULT;
    SettingsMap parsed;
    for(size_t p=0;p<bytes.size();){
        uint32_t pair[2];
        if(bytes.size()-p<sizeof(pair))return ERROR_INVALID_DATA;
        std::memcpy(pair,bytes.data()+p,sizeof(pair));p+=sizeof(pair);
        const uint32_t key=pair[0],n=pair[1];
        if(n>kMaxSettingBytes||n>bytes.size()-p||
           (Pointed(key)?n>MaxSize(key):n!=8))return ERROR_INVALID_DATA;
        if(!parsed.try_emplace(key,bytes.begin()+p,bytes.begin()+p+n).second)return ERROR_INVALID_DATA;
        p+=n;
    }
    dst.swap(parsed);
    return ERROR_SUCCESS;
}
uint32_t Load(){
    if(g_loaded)return ERROR_SUCCESS;
    auto err=ReadSettings(SettingsFile(),g_settings);
    g_loaded=err==ERROR_SUCCESS;
    return err;
}
uint32_t Save(const SettingsMap& entries) {
    std::vector<uint8_t> bytes;
    for(auto& [key,v]:entries){
        if(v.size()>kMaxSettingBytes||bytes.size()+8+v.size()>kMaxProfileBytes)return ERROR_FILE_TOO_LARGE;
        uint32_t pair[2]={key,uint32_t(v.size())};
        auto n=bytes.size();bytes.resize(n+8+v.size());
        std::memcpy(bytes.data()+n,pair,8);
        if(!v.empty())std::memcpy(bytes.data()+n+8,v.data(),v.size());
    }
    const auto path=SettingsFile();
    auto scratch=path;
    scratch+=L".tmp-"+std::to_wstring(GetCurrentProcessId())+L"-"+std::to_wstring(GetTickCount64());
    HANDLE h=CreateFileW(scratch.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,
                         FILE_ATTRIBUTE_NORMAL|FILE_FLAG_WRITE_THROUGH,nullptr);
    if(h==INVALID_HANDLE_VALUE)return GetLastError();
    DWORD done=0;
    bool ok=bytes.empty()|| (::WriteFile(h,bytes.data(),DWORD(bytes.size()),&done,nullptr)&&done==bytes.size());
    if(ok)ok=FlushFileBuffers(h)!=FALSE;
    if(!::CloseHandle(h))ok=false;
    if(ok&&MoveFileExW(scratch.c_str(),path.c_str(),MOVEFILE_REPLACE_EXISTING|MOVEFILE_WRITE_THROUGH))return ERROR_SUCCESS;
    auto err=ok?GetLastError():DWORD(ERROR_WRITE_FAULT);
    DeleteFileW(scratch.c_str());
    return err;
}