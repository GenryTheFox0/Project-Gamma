// A pulse selects only eligible waiters present at the time of the call.
// Reserve the result under the dispatch lock, so a later waiter cannot
// consume an old pulse and a scheduled thread cannot lose its notification.
static int32_t PulseExisting(Object& event){
    std::lock_guard lock(g_dispatch);
    const int32_t old=event.signal;
    SetSignal(event,0);
    for(auto* w:event.waiters){
        if(!w->objects||w->reserved!=UINT32_MAX)continue;
        const auto& group=*w->objects;
        if(w->all){
            if(!std::all_of(group.begin(),group.end(),[&](const ObjectRef& ref){
                return ref&&(ref.get()==&event||Satisfied(*ref,w->thread));
            }))continue;
            for(auto& ref:group)if(ref.get()!=&event)Consume(*ref,w->thread);
            w->reserved=kWait0;
        }else{
            auto it=std::find_if(group.begin(),group.end(),[&](const ObjectRef& ref){return ref.get()==&event;});
            if(it==group.end())continue;
            w->reserved=kWait0+uint32_t(it-group.begin());
        }
        w->cv.notify_one();
        if(!event.notification)break;
    }
    return old;
}
KERNEL_EXPORT(0x7F, KePulseEvent){
    auto event=FromPointer(a[0]);
    if(!event||event->type!=ObjType::Event)return 0;
    return uint32_t(PulseExisting(*event));
}
KERNEL_EXPORT(0xE2, NtPulseEvent){
    auto event=FromHandle(a[0]);
    if(!event)return kInvalidHandle;
    if(event->type!=ObjType::Event)return kObjectTypeMismatch;
    auto old=PulseExisting(*event);
    if(a[1])W32(a[1],uint32_t(old));
    return kSuccess;
}
KERNEL_EXPORT(0xFB, NtSignalAndWaitForSingleObjectEx){
    auto signal=FromHandle(a[0]),target=FromHandle(a[1]);
    if(!signal||!target)return kInvalidHandle;
    const auto limit=a[4]?int64_t(R64(a[4])):INT64_MAX;
    SuspendPoint();
    auto result=WaitFor({target},false,limit,(a[2]&0xff)!=0,signal.get());
    SuspendPoint();
    return result;
}
