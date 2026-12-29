"""Use the PC render queue for the USA title's immediate draws and surface changes."""
import os
import re


_END_SITES = {
    44: [(0x8288D8F8, 3)],                # inlined copy reached by UI and EFont
    64: [(0x8288D8F8, 3), (0x8288D940, 31), (0x8288DE80, 3), (0x8288DF20, 31)],
}
_STATE = {
    63: (0x82873630, 0x82874AF8, 0x8287BCB0),
    64: (0x8287E4C0, 0x8287EE18, 0x8287EF10, 0x8287F188, 0x8287F228, 0x8287F2C0, 0x8287F628,
         0x828802D0, 0x828829C8, 0x8288BFE8, 0x8288CE50),
    65: (0x828A0960,),
}


def _ordered_uploads(queue, one):
    queue = one(queue, 'BeginQuery, EndQuery, Poll, Signal, Job };',
                'BeginQuery, EndQuery, Poll, Signal, Job, RefreshUpload };')
    queue = one(queue, '    Op op = Op::Draw;', '''    Op op = Op::Draw;
    uint32_t uploadFirst = 0, uploadBytes = 0;''')
    queue = one(queue, '    void PassSignals() override {', '''    void RefreshPages(uint32_t first,uint32_t bytes) {
        // Merge only touching/overlapping ranges at the very tail of the
        // not-yet-published batch. Never move a refresh across another op.
        if(!pending_.empty() && pending_.back()->op==Op::RefreshUpload){
            auto& tail=*pending_.back();
            const auto oldEnd=tail.uploadFirst+tail.uploadBytes;
            if(first<=oldEnd && tail.uploadFirst<=first+bytes){
                tail.uploadFirst=std::min(first,tail.uploadFirst);
                tail.uploadBytes=std::max(oldEnd,first+bytes)-tail.uploadFirst;
                return;
            }
        }
        auto command=New(Op::RefreshUpload);
        command->uploadFirst=first;
        command->uploadBytes=bytes;
        Push(std::move(command));
    }

    void PassSignals() override {''')
    queue = one(queue, 'Op::EndQuery, Op::Poll};', 'Op::EndQuery, Op::Poll, Op::RefreshUpload};')
    queue = one(queue, '            case Op::Poll: Answer(c); break;', '''            case Op::Poll: Answer(c); break;
            case Op::RefreshUpload:
                // Open only watched physical pages. Texture and vertex
                // caches compare their own ranges against these counters.
                mem::Unwatch(mem::VirtualFromPhysical(c.uploadFirst),c.uploadBytes);
                break;''')
    point = 'std::unique_ptr<Backend> Threaded(app::Renderer renderer) {'
    return one(queue,point,'''void RefreshUpload(Backend& backend,uint32_t first,uint32_t bytes) {
    if(auto* threaded=dynamic_cast<ThreadedBackend*>(&backend))threaded->RefreshPages(first,bytes);
    else mem::Unwatch(mem::VirtualFromPhysical(first),bytes);
}

'''+point)


def _commit_sites(text, index, one):
    for pc, register in _END_SITES[index]:
        r = f'r{register}'
        point = f"""// {pc:08X} lwz r11, 13444({r})
	r11 = ppc_ld32(PPC_DISP({r}, 13444));
	// {pc+4:08X} stw r11, 48({r})
	ppc_st32(PPC_DISP({r}, 48), r11);"""
        text = one(text, point, f'// {pc:08X} EndVertices\n\tr11 = GammaCommitInline(uint32_t({r}));')
    return 'extern "C" unsigned GammaCommitInline(unsigned);\n' + text


def _lock_refresh(code, one):
    point = '// 8288BCE4 lwz r11, 2780(r31)'
    return one(code,point,'if(GammaLockUpload(ctx,uint32_t(r28),uint32_t(r26)))goto loc_8288BDB0;\n\t'+point)


def _native_batch(code,one):
    # Preserve the title's fence wait and pending-callback loop. Replace
    # WAIT_UNTIL packet generation only, with the batch sent at that point.
    point = '// 828867F4 lwz r11, 48(r31)'
    code = one(code,point,'''if(GammaSubmitDeviceBatch()){
        r3=r31;
        r4=ppc_ld32(PPC_DISP(r31,10908));
        r5=4;
        r6=0;
        goto pc_wait_for_device;
    }
    '''+point)
    point = '// 82886830 bl 0x82885C00'
    return one(code,point,'pc_wait_for_device:\n    '+point)


def _native_setup(code,one):
    # Keep allocation, teardown, status/writeback setup and the CPU ring
    # base for unsupported command paths. Leave registered observers able
    # to receive the original primary packet, then submit to the PC queue.
    primary = '// 82886CBC addis r10, r0, -16367'
    code = one(code,primary,'if(GammaInitializeSubmission(uint32_t(r31)))goto loc_82886AC0;\n    '+primary)
    point = '// 82886D50 lwz r11, 48(r31)'
    return one(code,point,'if(GammaSubmitDeviceBatch())goto loc_82886AC0;\n    '+point)


def _trace_primary(code, one):
    # The 10952 primary cursor and the +48 segment pointer are distinct.
    # Keep the second counter separate so the original A/B stays comparable.
    for pc,value,reg in [(0x82884DC8,31,30),(0x82884E10,4,3),(0x82885734,29,26),(0x82886C64,29,31)]:
        point=f'// {pc:08X} stw r{value}, 10952(r{reg})'
        code=one(code,point,f'GammaPrimaryStore(0x{pc:08X}u,uint32_t(r{reg}));\n\t'+point)
    return 'extern "C" void GammaPrimaryStore(unsigned,unsigned);\n'+code


def _trace_stores(code, sites):
    """Optional QA build only. Instrument actual +48 stores, after native exits."""
    starts = list(re.finditer(r'PPC_(?:UNOPTIMISED_)?FUNC\(__imp__sub_([0-9A-F]{8})\) \{',code))
    changed = []
    for fn in starts:
        owner = int(fn[1],16)
        if not 0x82873000 <= owner < 0x828A3C00:
            continue
        end = code.index('#undef PPC_SPILL',fn.end())
        block = code[fn.end():end]
        for line in re.finditer(r'// ([0-9A-F]{8}) stw r\d+, 48\((r\d+)\)\n([^\n]+)',block):
            if f'PPC_DISP({line[2]}, 48)' not in line[3] or 'ppc_st32(' not in line[3]:
                raise RuntimeError(f'Unexpected device store instruction {line[1]}')
            changed.append((fn.end()+line.start(),len(sites),line[2]))
            sites.append((owner,int(line[1],16)))
    for offset,idx,reg in reversed(changed):
        code = code[:offset]+f'GammaRingStore({idx},uint32_t({reg}));\n\t'+code[offset:]
    return 'extern "C" void GammaRingStore(unsigned,unsigned);\n'+code


def _trace_report(d9,sites,one):
    if not sites:
        raise RuntimeError('No GPU command stores found')
    table = ',\n'.join(f'    {{0x{owner:08X}u,0x{pc:08X}u}}' for owner,pc in sites)
    stats = '''struct RingStats {uint32_t owner,pc;std::atomic<uint64_t> count{0};};
static RingStats pc_ring_stats[]={
'''+table+'''
};
static std::atomic<uint64_t> pc_primary_stores=0,pc_primary_setup=0;
extern "C" void GammaPrimaryStore(uint32_t pc,uint32_t dev) {
    if(!g_g3_qa || !dev)return;
    const uint32_t holder=R32(0x83100ADCu);
    if(!holder || !mem::IsCommitted(holder) || R32(holder)!=dev)return;
    if(pc==0x82886C64u)pc_primary_setup.fetch_add(1,std::memory_order_relaxed);
    const auto n=pc_primary_stores.fetch_add(1,std::memory_order_relaxed)+1;
    if(n<=8)LOGR("PC GPU: index10952 pc=%08X count=%llu",pc,n);
}
extern "C" void GammaRingStore(uint32_t slot,uint32_t dev) {
    if(!g_g3_qa || !dev || slot>=std::size(pc_ring_stats))return;
    // Restrict evidence to the live primary graphics device. +48 of an
    // unrelated structure in these routines has no bearing on the ring.
    const uint32_t holder=R32(0x83100ADCu);
    if(!holder || !mem::IsCommitted(holder) || R32(holder)!=dev)return;
    auto& site=pc_ring_stats[slot];
    if(!site.count.fetch_add(1,std::memory_order_relaxed))
        LOGR("PC GPU: ring first owner=%08X pc=%08X",site.owner,site.pc);
}
static void GammaRingCheckpoint(uint32_t frame) {
    if(!g_g3_qa || (frame!=1 && frame%300))return;
    uint64_t total=0;
    for(auto& site:pc_ring_stats){
        const auto count=site.count.load(std::memory_order_relaxed);
        total+=count;
        if(count)LOGR("PC GPU: ring frame=%u owner=%08X pc=%08X stores=%llu",frame,site.owner,site.pc,count);
    }
    LOGR("PC GPU: main device ring frame=%u sites=%zu totalStores=%llu",frame,std::size(pc_ring_stats),total);
    LOGR("PC GPU: index10952 frame=%u total=%llu setup=%llu",frame,
        pc_primary_stores.load(std::memory_order_relaxed),pc_primary_setup.load(std::memory_order_relaxed));
}
'''
    point = 'namespace d3d {'
    d9 = one(d9,point, point+'\n'+stats)
    point = '                Backend()->Present(front);'
    return one(d9,point,'                GammaRingCheckpoint(sw);\n'+point)


def adapt(here, objects, source, put, one, d9):
    from gamma_workspace import build_root
    tree = build_root() / 'source/xexrecomp_port/generated/game'
    trace = os.getenv('GAMMA_TRACE_PM4')=='1'
    sites = []
    for index in sorted(_END_SITES.keys() | _STATE.keys()):
        key = f'ppc{index}'
        code = source(objects.get(key, tree / f'ppc_recomp.{index}.cpp'))
        if index in _END_SITES:
            code = _commit_sites(code, index, one)
        if index in _STATE:
            include = '#include "ppc_recomp_shared.h"'
            code = one(code, include, include + '''
extern "C" bool GammaHostGraphicsCommand(unsigned,PPCContext&);
extern "C" bool GammaSubmitDeviceBatch();
extern "C" bool GammaInitializeSubmission(unsigned);
extern "C" bool GammaLockUpload(PPCContext&,unsigned,unsigned);''')
            for pc in _STATE[index]:
                marker = f'PPC_FUNC(__imp__sub_{pc:08X}) {{'
                code = one(code, marker, marker+f'\n    if(GammaHostGraphicsCommand(0x{pc:08X}u,ctx))return;')
        if index == 64:
            code = _lock_refresh(code,one)
            code = _native_batch(code,one)
            code = _native_setup(code,one)
            if trace:
                code = _trace_primary(code,one)
        if trace and index in (63,64,65):
            code = _trace_stores(code,sites)
        objects[key] = put(f'host_commands_{index}.cpp', code)
    if trace:
        d9 = _trace_report(d9,sites,one)
        print(f'PC GPU: {len(sites)} primary device store probes enabled',flush=True)
    objects['gpu/threaded'] = put('host_commands_queue.cpp', _ordered_uploads(source(objects['gpu/threaded']),one))
    d9 = one(d9,'#include "gpu/backend.h"','''#include "gpu/backend.h"
namespace gpu { void RefreshUpload(Backend&,uint32_t,uint32_t); }''')
    point = '// Shaders: the library makes its object, the host translates the container\'s microcode as created'
    services = '\n'.join(source(here / name) for name in
                         ('host_commands.inc','host_commands.upload.inc','host_commands.present.inc',
                          'host_commands.state.inc'))
    d9 = one(d9, point, services + '\n' + point)
    d9 = one(d9, '    uint32_t room = RoomFor(dev, bytes);',
             '''    if (InlineOpen(dev)) return 0;
    uint32_t room = RoomFor(dev, bytes);''')
    d9 = one(d9, '    uint32_t room = RoomFor(dev, plan->total_bytes);',
             '''    if (InlineOpen(dev)) return fail();
    uint32_t room = RoomFor(dev, plan->total_bytes);''')
    point = "    // the title's own end sets the ring write pointer to this: a dword on, so the end shows"
    d9 = one(d9, point, '''    if (!::hulk::xex6534::g_host_services.Enabled()) {
        gpu::DrawArgs draw{};
        draw.prim = a[1];
        draw.count = a[2];
        StartInline(dev, draw, room, bytes, a[3]);
        return room;
    }
''' + point)
    point = '    W32(a[8], room);\n    uint32_t ring_at = R32(dev + kDevRingWrite);'
    d9 = one(d9, point, '''    W32(a[8], room);
    if (!::hulk::xex6534::g_host_services.Enabled()) {
        gpu::DrawArgs draw{};
        draw.prim = a[1];
        draw.count = a[4];
        draw.base_vertex = int32_t(a[2]);
        draw.index32 = plan->index32;
        draw.index_endian = plan->index_endian;
        draw.indices = static_cast<const uint8_t*>(HostPtr(room + plan->index_offset));
        StartInline(dev, draw, room, plan->vertex_bytes, a[6]);
        return 0;
    }
    uint32_t ring_at = R32(dev + kDevRingWrite);''')
    d9 = one(d9, '    auto ticket = g_events.Issue(query);',
             '''    auto ticket = g_events.Issue(query);
    if (InlineOpen(dev)) {
        ticket->Finish(false); // incomplete data cannot certify a GPU event
        return ticket;
    }''')
    return d9
