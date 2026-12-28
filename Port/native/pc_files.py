def desktop_files(files,one):
    files='#include "pc_stream.hpp"\n'+files
    files=one(files,'    FILE* fp = nullptr;', '''    FILE* fp = nullptr;
    bool asset=false;
    gamma_files::View view;''')
    files=one(files,'    std::string canonical{};','    std::string canonical{};\n    bool asset=false;')
    files=one(files,'    if (best->first == kCdRom) {','''    if (best->first == kCdRom) {
        for(const auto& part:parts)if(part=="..")return {};''')
    files=one(files,'if (std::optional<fs::path> host = OverlayPath(parts, best->second)) return {host->string()};','''if (std::optional<fs::path> host = OverlayPath(parts, best->second))
            return {host->string(),false,nullptr,{}, {},true};''')
    files=one(files,'    return {MatchCase(best->second, parts).string()};','    return {MatchCase(best->second, parts).string(),false,nullptr,{}, {},best->first==kCdRom};')
    for kind in ('OpenDirectory','OpenHostFile'):
        name='uint32_t '+kind+'(const std::string& host, bool exists, const OpenRequest& r, std::shared_ptr<NativeSaveStage> stage = {}) {'
        files=one(files,name,name.replace('stage = {})','stage = {}, bool asset=false)'))
    assert files.count('    f->host = host;')==2
    files=files.replace('    f->host = host;','    f->host = host;\n    f->asset=asset;')
    files=one(files,'    FILE* fp = std::fopen(host.c_str(), m.mode);','''    // Never open the shared source archives with write permissions.
    FILE* fp = asset ? _wfopen(fs::path(host).c_str(),L"rb") : std::fopen(host.c_str(),m.mode);''')
    files=one(files,'    f->fp = fp;','''    f->fp = fp;
    if(asset && (f->xbox.ends_with(".ARC") || f->xbox.ends_with(".IND") ||
                 f->xbox.ends_with(".USM") || f->xbox.ends_with(".BIN"))){
        if(f->view.open(fp)&&std::getenv("GAMMA_QA_MUTE")){
            static std::atomic_flag first=ATOMIC_FLAG_INIT;
            if(!first.test_and_set())LOGR("PC stream: mapped read-only assets active");
        }
    }''')
    files=one(files,'    if ((r.options & kDirectoryFile) || is_dir) return OpenDirectory(t.host, exists, r);','''    if(t.asset){
        if(!exists){IoStatus(r.iosb,kObjectNameNotFound,kDoesNotExist);return kObjectNameNotFound;}
        if((r.options&kDeleteOnClose) || (r.disposition!=kOpen && r.disposition!=kOpenIf)){
            IoStatus(r.iosb,kAccessDenied,0);return kAccessDenied;
        }
    }
    if ((r.options & kDirectoryFile) || is_dir) return OpenDirectory(t.host,exists,r,{},t.asset);''')
    files=one(files,'    return OpenHostFile(t.host, exists, r);','    return OpenHostFile(t.host,exists,r,{},t.asset);')
    files=one(files,'    if (f.entry) return MountedDisc()->Read(*f.entry, pos, HostPtr(at), chunk);','''    if(f.view.ready())return f.view.read(pos,HostPtr(at),chunk);
    if (f.entry) return MountedDisc()->Read(*f.entry, pos, HostPtr(at), chunk);''')
    files=one(files,'    if (write && f->entry) return kAccessDenied;','    if (write && (f->entry||f->asset))return kAccessDenied;')
    files=one(files,'    if (f->fp && !Seek(f->fp, pos)) {','    if (f->fp && !f->view.ready() && !Seek(f->fp, pos)) {')
    files=one(files,'    if (f->entry && cls != kFilePosition && cls != kFileBasic) return kAccessDenied;', '    if ((f->entry||f->asset) && cls!=kFilePosition && cls!=kFileBasic)return kAccessDenied;')
    files=files.replace('    if (target.stage) return kAccessDenied;', '    if (target.stage||target.asset)return kAccessDenied;')
    files=one(files,'bool CloseNativeSaveStage(', """bool FlushActiveSlot(const std::string& link) {
    std::lock_guard admission(g_stage_admission);
    std::shared_ptr<NativeSaveStage> stage;
    {
        std::lock_guard links(g_links_lock);
        stage=g_native_stage;
        if(!stage||stage->closed||stage->link!=Upper(Normalize(link)))return false;
    }
    std::lock_guard opened(g_open_lock);
    for(auto* file:g_open){
        if(file->stage!=stage)continue;
        std::lock_guard lock(file->io);
        if(file->fp&&(std::fflush(file->fp)!=0||_commit(_fileno(file->fp))!=0))stage->failed=true;
    }
    return !stage->failed;
}

bool CloseNativeSaveStage(""")
    return files
