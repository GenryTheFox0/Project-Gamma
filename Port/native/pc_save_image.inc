// Optional previews belong to the same local save profile, outside
// the game data and the save serializer. Never use a caller's path.
namespace {
constexpr uint32_t maxPreview=4u<<20;
uint32_t SavePreview(const Args& a,bool store){
    if(!a[1]||!HulkSaveType(R32(a[1]+kContentType))||
       !hulk::save::IsHulkSaveSlot(FileNameOf(a[1])))return kErrorNotFound;
    if(!store&&!a[3])return kErrorInvalidParameter;
    std::lock_guard lock(g_hulk_save_lock);
    try{
        const auto root=HulkSaveRoot();
        if(!native_save::Layout(root))return kErrorPathNotFound;
        const auto image=root/L"Headers"/L"HULK.preview.png";
        const bool present=fs::exists(native_save::Status(image));
        if(store){
            constexpr uint8_t signature[]={137,80,78,71,13,10,26,10};
            if(!a[2]||a[3]<sizeof(signature)||a[3]>maxPreview||uint64_t(a[2])+a[3]>0x100000000ull ||
               std::memcmp(HostPtr(a[2]),signature,sizeof(signature)))return kErrorInvalidParameter;
            if(present){
                auto previous=native_save::Read(image,maxPreview);
                if(previous.size()==a[3]&&!std::memcmp(previous.data(),HostPtr(a[2]),previous.size()))return kErrorSuccess;
            }
            if(!present)fs::create_directories(image.parent_path());
            return hulk::save::CommitMetadata(image,HostPtr(a[2]),a[3],present)?kErrorSuccess:kErrorFunctionFailed;
        }
        const uint32_t capacity=R32(a[3]);
        if(!present){W32(a[3],0);return kErrorNotFound;}
        auto bytes=native_save::Read(image,maxPreview);
        W32(a[3],uint32_t(bytes.size()));
        if(!a[2])return kErrorSuccess;
        if(bytes.size()>capacity)return kErrorInsufficientBuffer;
        std::memcpy(HostPtr(a[2]),bytes.data(),bytes.size());
        return kErrorSuccess;
    }catch(...){return kErrorFunctionFailed;}
}
}
XAM_EXPORT(0x260, XamContentSetThumbnail){return Complete(a[4],SavePreview(a,true));}
XAM_EXPORT(0x261, XamContentGetThumbnail){return Complete(a[4],SavePreview(a,false));}
