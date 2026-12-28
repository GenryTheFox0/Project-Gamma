// Permissions are tracked per committed page, not per entire reservation.
// Host code lives in the executable. This API can only change game data.
uint32_t ProtectDataPages(uint32_t& address,uint32_t& length,uint32_t mode,uint32_t& old){
    constexpr uint32_t badProtection=0xc0000045u;
    if(!length||address<kVirtualBase||uint64_t(address)+length>kLargeEnd)return kStatusInvalidParameter;
    if(mode!=PAGE_READONLY&&mode!=PAGE_NOACCESS&&mode!=PAGE_READWRITE)return badProtection;
    const auto first=address&~(kPage-1u),end=(address+length+kPage-1u)&~(kPage-1u);
    std::lock_guard<std::recursive_mutex> lock(g_lock);
    uint32_t start=0;
    auto* r=FindReservation(first,&start);
    if(!r||end>start+r->size)return kStatusConflictingAddresses;
    const uint32_t i=(first-start)/kPage,j=(end-start)/kPage;
    for(uint32_t n=i;n<j;++n)if(!r->commit[n])return kStatusNotCommitted;
    if(r->permissions.empty())r->permissions.assign(r->commit.size(),r->protect);
    DWORD previous=0;
    if(!VirtualProtect(g_base+first,end-first,mode,&previous))return badProtection;
    old=r->permissions[i];
    std::fill(r->permissions.begin()+i,r->permissions.begin()+j,mode);
    address=first;length=end-first;
    return 0;
}
