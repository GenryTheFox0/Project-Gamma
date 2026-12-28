def desktop_queue(backend,d3d,one):
    # The render thread submits a fence and keeps processing draws. Only
    # GetData asks the GPU about its completion, without a renderer drain.
    backend=one(backend,'#include "gamma_textures.h"','#include "gamma_textures.h"\n#include "pc_fence.h"')
    backend=one(backend,'    bool WaitForEventQuery() override;','''    bool WaitForEventQuery() override;
    bool Publish(gamma_gpu::Marker& marker) {
        if(!KickNative(false)){marker.Finish(false);return false;}
        marker.Arm(fence_.Get(),fence_value_);
        return true;
    }''')
    backend=one(backend,'std::unique_ptr<Backend> CreateBackend() { return std::make_unique<D3D12Backend>(); }','''bool PublishMarker(Backend& backend,gamma_gpu::Marker& marker) {
    if(auto* direct=dynamic_cast<D3D12Backend*>(&backend))return direct->Publish(marker);
    const auto ok=backend.WaitForEventQuery();
    marker.Finish(ok);return ok;
}
std::unique_ptr<Backend> CreateBackend() { return std::make_unique<D3D12Backend>(); }''')
    start=backend.index('bool D3D12Backend::WaitNativeFence(')
    end=backend.index('void D3D12Backend::CloseOpenQuerySegments',start)
    backend=backend[:start]+'''bool D3D12Backend::WaitNativeFence(uint64_t value) {
    if(lost_.load())return false;
    auto completed=fence_->GetCompletedValue();
    if(completed!=UINT64_MAX&&completed>=value)return true;
    if(completed==UINT64_MAX||!event_||FAILED(fence_->SetEventOnCompletion(value,event_))){
        lost_=true;return false;
    }
    // The single render owner has exactly one waiter on this auto-reset
    // event. The separate low-latency frame waiter has its own event.
    if(WaitForSingleObject(event_,5000)!=WAIT_OBJECT_0){
        lost_=true;return false;
    }
    completed=fence_->GetCompletedValue();
    if(completed==UINT64_MAX||completed<value||FAILED(dev_->GetDeviceRemovedReason())){
        lost_=true;return false;
    }
    return true;
}

'''+backend[end:]
    d3d=one(d3d,'#include "hulk_6534_event.h"','#include "pc_fence.h"')
    d3d=d3d.replace('::hulk::xex6534::EventTable','::gamma_gpu::Markers')
    start=d3d.index('    Backend()->Run([ticket, qen, query]')
    end=d3d.index('    return ticket;',start)
    d3d=d3d[:start]+'''    Backend()->Run([ticket,qen,query](gpu::Backend& renderer,uint64_t) {
        const auto issued=gpu::PublishMarker(renderer,*ticket);
        if(!issued)LOGE("PC GPU: query %08X failed",query);
        else if(g_g3_qa&&qen==1)LOGR("PC GPU: native event query active");
    });
'''+d3d[end:]
    i=d3d.index('PPC_FUNC(GUEST(D3DQuery_GetData)) {')
    p=d3d.index('        std::lock_guard lock(g_lock);',i)
    d3d=d3d[:p]+d3d[p:].replace('        std::lock_guard lock(g_lock);','        std::unique_lock lock(g_lock);',1)
    d3d=one(d3d,'        const auto st = ticket ? ticket->Status() : EventStatus::Failed;',"""        auto st=ticket?ticket->Status():EventStatus::Failed;
        if(st==EventStatus::Pending&&ticket->RepeatedPoll()){
            lock.unlock();
            ticket->PauseUntilReady();
            lock.lock();
            if(g_events.Find(query)!=ticket){ctx.r[3]=1;return;}
            st=ticket->Status();
        }""")
    return backend,d3d
