// Offline profile and the actual volume that hosts it.
constexpr uint32_t kPcStorageBytes=0x50;
std::string LocalProfileName(){return std::string("GAMMA ")+std::to_string(gamma_profiles::active);}
std::vector<uint8_t> ReadLocalStorage(){
    std::error_code ec;
    auto volume=fs::space(gamma_profiles::saves(gamma_profiles::active),ec);
    if(ec||volume.capacity==uintmax_t(-1)||volume.available==uintmax_t(-1))return {};
    std::vector<uint8_t> out(kPcStorageBytes);
    out[3]=out[7]=uint8_t(kHardDisk);
    for(int i=0;i<8;i++){
        out[8+i]=uint8_t(volume.capacity>>(56-8*i));
        out[16+i]=uint8_t(volume.available>>(56-8*i));
    }
    const auto text=LocalProfileName();
    for(size_t i=0;i<text.size()&&i<27;++i)out[0x19+i*2]=uint8_t(text[i]);
    return out;
}
XAM_EXPORT(0x25E, XamContentGetDeviceData) {
    auto item=ReadLocalStorage();
    if(item.empty())return kErrorPathNotFound;
    if(!a[1])return kErrorInvalidParameter;
    std::memcpy(HostPtr(a[1]),item.data(),item.size());
    return kErrorSuccess;
}
XAM_EXPORT(0x25F, XamContentGetDeviceName) {
    auto text=LocalProfileName();
    if(!a[1]||a[2]<=text.size())return kErrorInsufficientBuffer;
    for(uint32_t i=0;i<=text.size();++i)W16(a[1]+i*2,uint8_t(text[i]));
    return kErrorSuccess;
}
XAM_EXPORT(0x25D, XamContentCreateDeviceEnumerator) {
    if(!a[2]||!a[4]||a[2]>UINT32_MAX/kPcStorageBytes)return kErrorInvalidParameter;
    auto e=std::make_shared<Enumerator>();
    e->item_size=kPcStorageBytes;e->per_call=a[2];
    auto storage=ReadLocalStorage();
    if(!storage.empty())e->items.push_back(std::move(storage));
    if(a[3])W32(a[3],a[2]*kPcStorageBytes);
    W32(a[4],NewEnumerator(e));
    return kErrorSuccess;
}
XAM_EXPORT(0x267, XamContentFlush) {
    std::string root=RootLink(ReadCString(a[0]));
    uint32_t status=kErrorPathNotFound;
    {
        std::lock_guard lock(g_hulk_save_lock);
        if(g_hulk_mount && SameHulkLink(root,g_hulk_mount->link))
            status=FlushActiveSlot(root)?kErrorSuccess:kErrorFunctionFailed;
    }
    return Complete(a[1],status);
}
XAM_EXPORT(0x268, XamContentResolve) {
    if(!a[1]||!a[2]||!a[3])return kErrorInvalidParameter;
    const auto type=R32(a[1]+kContentType);
    std::string name;
    if(HulkSaveType(type)){
        std::lock_guard lock(g_hulk_save_lock);
        if(!g_hulk_mount||!hulk::save::IsHulkSaveSlot(FileNameOf(a[1])))return kErrorPathNotFound;
        name=g_hulk_mount->device;
    }else{
        name=PackagePath(a[0],a[1]);
        std::error_code ec;
        auto host=ResolvePath(name,0);
        if(host.empty()||!fs::is_directory(host,ec)||ec)return kErrorPathNotFound;
    }
    if(name.size()>=a[3])return kErrorInsufficientBuffer;
    std::memcpy(HostPtr(a[2]),name.c_str(),name.size()+1);
    return kErrorSuccess;
}
