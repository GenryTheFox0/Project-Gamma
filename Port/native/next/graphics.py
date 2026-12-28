"""Opt-in next build only. Apply after host_commands.adapt, before put(d3d9/d3d12)."""
from pathlib import Path
import re

_here = Path(__file__).resolve().parent


def _insert_before(text, one, marker, body):
    return one(text, marker, body + '\n' + marker)


def _device_units(text, unit, one):
    # All three units may execute an original packet producer on a fallback.
    # Its first actual cursor read must see a real allocation. CPU-only
    # lifecycle checks and resources whose +48 is not a GPU cursor are excluded.
    header = '#include "ppc_recomp_shared.h"'
    text = one(text, header, header + '''
extern "C" bool GraphicsOwnsDevice(unsigned);
extern "C" bool GraphicsSetDevice(PPCContext&);
extern "C" void GraphicsRequireStorage(unsigned,unsigned);''')
    if unit == 64:
        body = 'PPC_FUNC(__imp__sub_828869C0) {'
        text = one(text, body, body+'\n    if(GraphicsSetDevice(ctx))return;')
        # Release/unbind is mandatory with an empty desktop queue, too.
        for pc, reg, label in [(0x82894FD0,31,0x82895008), (0x828954B0,30,0x828954B8),
                               (0x82895530,31,0x82895538), (0x8289554C,31,0x82895558)]:
            branch = f'// {pc:08X} bc 12, 26, 0x{label:08X}\n\tif (cr6.eq) goto loc_{label:08X};'
            text = one(text,branch,branch.replace('cr6.eq)',f'cr6.eq && !GraphicsOwnsDevice(uint32_t(r{reg})))'))
    if unit == 65:
        # The title's existing single-queue branch skips all six hardware
        # consumers. Do not change the device flags reported back to it.
        key = '// 8289EC94 rlwinm r11, r11, 0, 23, 23'
        text = _insert_before(text,one,key,'if(GraphicsOwnsDevice(uint32_t(r30)))r11|=0x100u;')
    skip = {0x828869C0,0x82894FB0,0x82895498,0x82895510,0x8289EC80}
    starts = list(re.finditer(r'PPC_(?:UNOPTIMISED_)?FUNC\(__imp__sub_([0-9A-F]{8})\) \{',text))
    edits=[]
    for fn in starts:
        pc=int(fn[1],16)
        if not 0x82873000<=pc<0x828A3C00 or pc in skip:
            continue
        end=text.index('#undef PPC_SPILL',fn.end())
        block=text[fn.end():end]
        # A writer may have several independent entry branches. Guard the
        # reads in the old implementation only, below the native return.
        touches=('0x82886428' in block or re.search(
            r'// \w+ (?:stw r\d+, 48|lwz r\d+, (?:149[0123]\d|14896|10952))\(r\d+\)',block))
        if not touches:
            continue
        loads=r'// ([0-9A-F]{8}) lwz r\d+, (48|52|56|10952|14896|14900|14904|14908|14912|14916|14924|14928|14936)\(r(\d+)\)\n([^\n]+)'
        for m in re.finditer(loads,block):
            reg=int(m[3])
            if reg==1:continue
            if f'PPC_DISP(r{reg}, {m[2]})' not in m[4]:
                raise RuntimeError('Unexpected command cursor '+m[1])
            edits.append((fn.end()+m.start(),reg,m[1]))
    for offset,reg,pc in reversed(edits):
        guard=f'GraphicsRequireStorage(uint32_t(r{reg}),0x{pc}u);\n\t'
        text=text[:offset]+guard+text[offset:]
    if not edits:
        raise RuntimeError('No command cursor sites in '+str(unit))
    return text


def _device(d9, source, one):
    mark='// Native immediate draws. The title still writes the data through its'
    d9=_insert_before(d9,one,mark,source(_here/'graphics_device.inc'))
    # 8289538C and 82885C54 only require a fence. The other MakeSpace
    # callers can write to the returned address and need compatibility RAM.
    pos='''HLE_FUNC(D3D_MakeSpace) {
    constexpr uint32_t kScratchRing = 0x10000;
    uint32_t dev = a[0];
    UseCpuFences(dev);'''
    d9=one(d9,pos,pos+'''
    if(PcSubmissionActive(dev)){
        const uint32_t caller=uint32_t(ctx.lr);
        const bool fenceOnly=caller==0x82895390u || caller==0x82885C58u;
        if(!fenceOnly)GraphicsRequireStorage(dev,caller);
        if(lazyOwner.load(std::memory_order_acquire)==dev){
            if(XDK_Device_KickFences==1)W32(dev+kDevFence,R32(dev+kDevFence)+2);
            const auto writeback=R32(dev+kDevWriteback);
            if(writeback)PassFence(writeback,R32(dev+kDevFence)-2);
            return 0; // the two USA callers discard r3
        }
    }''')
    return d9


def _desktop_frames(queue, d12, source, one):
    descriptor=source(_here/'graphics_frame.inc')
    header='#include "gpu/xenos_format.h"'
    queue=one(queue,header,header+'\n'+descriptor)
    d12=one(d12,header,header+'\n'+descriptor)
    queue=one(queue,'    uint32_t front[6] = {};','''    uint32_t front[6] = {}; // non-D3D12 fallback only
    std::unique_ptr<DesktopFrameView> desktopFrame;''')
    queue=one(queue,'        std::memcpy(c->front, front, sizeof(c->front));','''        if(HasDesktopPresenter(*inner_)){
            // Only decode when a real front surface or its state changes.
            if(!validView_ || std::memcmp(lastFront_,front,sizeof(lastFront_))){
                preparedView_=DecodeDesktopFrame(front);
                std::memcpy(lastFront_,front,sizeof(lastFront_));
                validView_=true;
            }
            if(!c->desktopFrame)c->desktopFrame=std::make_unique<DesktopFrameView>();
            *c->desktopFrame=preparedView_;
            c->desktopFrame->sequence=queued_presents_+1;
        }else{
            c->desktopFrame.reset();
            std::memcpy(c->front,front,sizeof(c->front));
        }''')
    queue=one(queue,'            case Op::Present: inner_->Present(c.front); break;', '''            case Op::Present:
                if(c.desktopFrame)DispatchDesktopFrame(*inner_,*c.desktopFrame);
                else inner_->Present(c.front);
                break;''')
    queue=one(queue,'    uint64_t queued_presents_ = 0;','''    DesktopFrameView preparedView_{};
    uint32_t lastFront_[6]{};
    bool validView_=false;
    uint64_t queued_presents_ = 0;''')
    d12=one(d12,'    void Present(const uint32_t front[6]) override;', '''    void Present(const uint32_t front[6]) override;
    void PresentDesktop(const DesktopFrameView& image);''')
    d12=one(d12,'    void ShowFrame(const xenos::TextureFetch& t);','    void ShowFrame(const DesktopFrameView& image);')
    d12=one(d12,'void D3D12Backend::ShowFrame(const xenos::TextureFetch& t) {',
            'void D3D12Backend::ShowFrame(const DesktopFrameView& image) {\n    const auto& t=image.source;')
    a=d12.index('void D3D12Backend::ShowFrame(')
    b=d12.index('void D3D12Backend::Present(',a)
    show=d12[a:b]
    show=one(show,'resolved_.find(ResolvedKey(t.base, 0))','resolved_.find(image.resolvedKey)')
    if show.count('ComponentMapping(t)') not in (2,3):raise RuntimeError('Frame mapping changed')
    show=show.replace('ComponentMapping(t)','image.mapping')
    show=one(show,'image.mapping, t.width, t.height','image.mapping, image.width, image.height')
    d12=d12[:a]+show+d12[b:]
    d12=one(d12,'''void D3D12Backend::Present(const uint32_t front[6]) {
    xenos::TextureFetch t = xenos::DecodeTextureFetch(front);''',
            '''void D3D12Backend::Present(const uint32_t front[6]) {
    PresentDesktop(DecodeDesktopFrame(front));
}
void D3D12Backend::PresentDesktop(const DesktopFrameView& image) {
    const auto& t=image.source;
    if((image.sequence==1 || (image.sequence && image.sequence%600==0)) && std::getenv("GAMMA_QA_MUTE"))
        LOGR("PC graphics: D3D12 frame=%llu source=%08X size=%ux%u",image.sequence,
             uint32_t(image.resolvedKey),image.width,image.height);''')
    if d12.count('ShowFrame(t);')!=2:raise RuntimeError('Photo and main presentation paths changed')
    d12=d12.replace('ShowFrame(t);','ShowFrame(image);')
    pos='std::unique_ptr<Backend> CreateBackend() { return std::make_unique<D3D12Backend>(); }'
    d12=_insert_before(d12,one,pos,'''DesktopFrameView DecodeDesktopFrame(const uint32_t* words) {
    DesktopFrameView out;
    out.source=xenos::DecodeTextureFetch(words);
    out.resolvedKey=ResolvedKey(out.source.base,0);
    out.mapping=ComponentMapping(out.source);
    out.width=out.source.width;
    out.height=out.source.height;
    return out;
}
bool HasDesktopPresenter(Backend& backend) {
    return dynamic_cast<D3D12Backend*>(&backend)!=nullptr;
}
void DispatchDesktopFrame(Backend& backend,const DesktopFrameView& image) {
    // ThreadedBackend drains outstanding work before switching renderers.
    // A generation mismatch must never present the wrong texture.
    if(auto* d3d=dynamic_cast<D3D12Backend*>(&backend))d3d->PresentDesktop(image);
    else NoRenderer();
}''')
    return queue,d12


def adapt(here,objects,source,put,one,d9,d12):
    """Used only by the next candidate driver. Reuse its isolated put()."""
    pending={}
    for index in (63,64,65):
        name=f'ppc{index}'
        pending[name]=(f'graphics_unit_{index}.cpp',_device_units(source(objects[name]),index,one))
    d9=_device(d9,source,one)
    queue,d12=_desktop_frames(source(objects['gpu/threaded']),d12,source,one)
    pending['gpu/threaded']=('graphics_queue.cpp',queue)
    for name,pair in pending.items():objects[name]=put(*pair)
    return d9,d12
