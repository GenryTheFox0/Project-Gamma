def add_services(sdk,here,objects,source,put,one,net):
    system=source(objects['kernel/xboxkrnl'])
    objects['kernel/xboxkrnl']=put('pc_system.cpp',system+'\n'+source(here/'more_services.inc'))
    api=source(sdk/'kernel/objects.cpp')
    api=one(api,'#include "kernel/kernel.h"','#include "kernel/exports.h"')
    api=one(api,'struct Waiter {','''struct Waiter {
    const std::vector<ObjectRef>* objects=nullptr;
    uint32_t thread=0,reserved=UINT32_MAX;
    bool all=false;''')
    api=one(api,'static uint32_t WaitFor(const std::vector<ObjectRef>& objs, bool wait_all, int64_t timeout, bool alertable) {',
            'static uint32_t WaitFor(const std::vector<ObjectRef>& objs, bool wait_all, int64_t timeout, bool alertable,Object* signal=nullptr) {')
    api=one(api,'    Queued queued{objs};\n    for (;;) {','''    Queued queued{objs};
    queued.w.objects=&objs;
    queued.w.thread=me;
    queued.w.all=wait_all;
    if(signal){
        switch(signal->type){
            case ObjType::Event:SetSignal(*signal,1);Wake(*signal);break;
            case ObjType::Semaphore:
                if(signal->signal==INT32_MAX||(signal->limit&&signal->signal>=signal->limit))return kSemaphoreLimitExceeded;
                SetSignal(*signal,signal->signal+1);Wake(*signal);break;
            case ObjType::Mutant:
                if(signal->owner!=me||!signal->recursion)return kMutantNotOwned;
                if(--signal->recursion==0){
                    signal->owner=0;SetSignal(*signal,1);Wake(*signal);
                }
                break;
            default:return kObjectTypeMismatch;
        }
    }
    for (;;) {
        if(queued.w.reserved!=UINT32_MAX)return queued.w.reserved;''')
    api=one(api,'int32_t SetEvent(Object& o) {',source(here/'host_events.inc')+'\nint32_t SetEvent(Object& o) {')
    objects['kernel/objects']=put('pc_objects.cpp',api)
    # The existing Winsock event API uses a kernel handle to the native
    # condition variable. Pair it with the same handle table and error slot.
    point='XAM_EXPORT(0x1B, NetDll_WSAGetLastError) { return t_error; }'
    net=one(net,point,point+'''
XAM_EXPORT(0x1C, NetDll_WSASetLastError){t_error=a[0];return 0;}
XAM_EXPORT(0x1E, NetDll_WSACloseEvent){
    auto ref=FromHandle(a[0]);
    if(!ref||ref->type!=ObjType::Event||!kernel::CloseHandle(a[0])){t_error=6;return 0;}
    return 1;
}
XAM_EXPORT(0x1F, NetDll_WSASetEvent){
    auto ref=FromHandle(a[0]);
    if(!ref||ref->type!=ObjType::Event){t_error=6;return 0;}
    kernel::SetEvent(*ref);return 1;
}
XAM_EXPORT(0x20, NetDll_WSAResetEvent){
    auto ref=FromHandle(a[0]);
    if(!ref||ref->type!=ObjType::Event){t_error=6;return 0;}
    kernel::ResetEvent(*ref);return 1;
}''')
    xma='#include "voice_ranges.hpp"\n'+source(sdk/'audio/xma.cpp')
    xma=one(xma,'    uint32_t packet = 0;', '    uint32_t bit=0;\n    uint32_t packet = 0;')
    xma=one(xma,'    c.decoder->Packet(static_cast<const uint8_t*>(HostPtr(c.input[c.current] + c.packet * kPacketBytes)), c.pcm);',"""    if(c.packet>=c.packets[c.current])return false;
    static_assert(kPacketBytes==pc_voice::kPacketSize);
    const auto* raw=static_cast<const uint8_t*>(HostPtr(c.input[c.current]+c.packet*kPacketBytes));
    pc_voice::Packet fragment;
    c.decoder->Packet(pc_voice::slice(raw,c.bit,fragment),c.pcm);
    c.bit=0;""")
    xma=one(xma,'}  // namespace kernel',source(here/'voice_offsets.inc')+'\n} // namespace kernel')
    objects['audio/xma']=put('pc_sound.cpp',xma)
    content=source(objects['xam/content'])
    i=content.index('// (device, XDEVICE_DATA out)')
    content=content[:i]+source(here/'pc_profile_services.inc')+'\n'+content[content.index('// (user, XCONTENT_DATA, image,',i):]
    content=one(content,'using namespace xam;', 'using namespace xam;\nbool FlushActiveSlot(const std::string&);')
    content=one(content,'XAM_EXPORT(0x265, XamContentGetDeviceState) { return Complete(a[1], kErrorSuccess); }','XAM_EXPORT(0x265, XamContentGetDeviceState) {return Complete(a[1],ReadLocalStorage().empty()?kErrorPathNotFound:kErrorSuccess);}')
    content=one(content,'XAM_EXPORT(0x260, XamContentSetThumbnail) { return Complete(a[4], kErrorSuccess); }',source(here/'pc_save_image.inc'))
    api=source(sdk/'xam/xam.cpp')
    start='XAM_EXPORT(0x1F4, XMsgInProcessCall) {'
    api=one(api,start,"""XAM_EXPORT(0x1F6, XMsgSystemProcessCall){
    if(a[1]==kMsgInviteAccepted)return kHresultFail;
    uint32_t result=kErrorSuccess;
    if(StatsMessage(a[1],a[2],result)||AchievementsMessage(a[1],a[2],result)||MusicMessage(a[1],a[2],result))
        return result;
    return kErrorNotFound;
}

"""+start)
    objects['xam/xam']=put('pc_services.cpp',api)
    objects['xam/content']=put('pc_content.cpp',content)
    return net
