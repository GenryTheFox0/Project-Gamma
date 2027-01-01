"""GAMMA Beta 4 host audio for the USA build.

Call adapt after the title, hardware and client overlays and before the
shared clock and bulk-memory passes. All .inc files are embedded so the
incremental build notices changes even when a compiler unit is reused.

The normal Windows worker owns graph scheduling (828BBA18 / 828BBB88),
PCM16 stream consumption (828B9D28 / 828DAFF8), channel sends and gain
ramps (828DE960 / 828B05C0), and delivery to the XAudio2 queue (828DD508).
The game still owns source lifetime, its interleaved ring, the mapped planar
views, opt-in callbacks and uncommon DSPs. No second decoder or output queue
is started. The existing movie clock, output matrix and limiter stay shared.

The installed XDK symbol sets 84933976 and C15CD8D3 agree on the layout
of XAUDIODRVPERFCOUNTER for ordinal 509, selector 0 at 828B39C0. Only
the derived ABI and real Windows measurements enter the executable.

Run python -m audit.check_mixer_pc for differential tests against local title
functions, then python -m audit.check_mixer_perf for bounds and concurrency.
"""


def measure(here, jobs, source, put, one):
    endpoint = source(jobs['audio/xaudio2'])
    hw = source(jobs['+hw'])
    anchor = 'using Microsoft::WRL::ComPtr;'
    endpoint = one(endpoint, anchor, anchor + '\n' + source(here / 'mixer_pc.performance.inc'))
    endpoint = one(endpoint, '    g_device = d.release();',
                   '    gamma_mixer::outputTiming.start();\n    g_device = d.release();')
    anchor = '    peak=gamma_audio::decode(src,dest,count);'
    endpoint = one(endpoint, anchor, '    const auto begin = gamma_mixer::DriverCounter::now();\n' + anchor)
    anchor = '    gamma_media::Write(dest,count);'
    endpoint = one(endpoint, anchor, anchor + '\n    const auto split = gamma_mixer::DriverCounter::now();')
    anchor = '    // Muting test runs happens after the real conversion and dynamics.'
    endpoint = one(endpoint, anchor, '    const auto end = gamma_mixer::DriverCounter::now();\n' + anchor)
    anchor = '        d.next=(d.next+kRing-1)%kRing;\n        return false;\n    }'
    endpoint = one(endpoint, anchor, anchor + '\n    gamma_mixer::outputTiming.packet(begin,split,end);')
    old = '''// 828B39C0 only establishes r4 = 0. No validated layout or length for r3.
// The PC XAUDIO2_PERFORMANCE_DATA structure is not an ABI substitute.
KERNEL_EXPORT(0x1FD, XAudioQueryDriverPerformance) { return static_cast<uint32_t>(E_NOTIMPL); }'''
    hw = one(hw, old, source(here / 'mixer_pc.query.inc'))
    jobs['+hw'] = put('mixer_pc_services.cpp', hw)
    jobs['audio/xaudio2'] = put('mixer_pc_output.cpp', endpoint)


def hook(unit, function, call, result, one):
    """Let the PC routine answer a title function when it accepts the arguments."""
    point = f'PPC_FUNC(__imp__sub_{function}) {{'
    return one(unit, point, point + f'''
    {{
        {result};
        if ({call}) {{
            ctx.r[3] = {result.split()[1]};
            return;
        }}
    }}''')


def adapt(here, jobs, source, put, one):
    client = source(jobs['+client'])
    routes = source(jobs['ppc65'])
    pcm = source(jobs['ppc66'])
    if '828BA1F0 bl 0x828CA5A8' not in pcm or '828C7948 vupkhsh128' not in pcm:
        raise RuntimeError('Expected the corrected USA PCM16 source')
    pcm = 'extern "C" bool GammaPcPcm(unsigned,unsigned*);\n' + pcm
    pcm = hook(pcm, '828CA5A8', 'GammaPcPcm(unsigned(ctx.r[3]), &consumed)', 'unsigned consumed', one)
    from gamma_workspace import build_root
    effects = source(jobs.get('ppc67', build_root() / 'source/xexrecomp_port/generated/game/ppc_recomp.67.cpp'))
    point = '#include "ppc_recomp_shared.h"'
    effects = one(effects, point, point + '\nextern "C" bool GammaPcEffects(PPCContext&,unsigned);')
    for mode, pc in enumerate(('828DF4B0', '828DFCC0', '828DE960')):
        anchor = 'PPC_FUNC(__imp__sub_' + pc + ') {'
        effects = one(effects, anchor, anchor + '\n    if (GammaPcEffects(ctx,' + str(mode) + ')) return;')
    # Pin the two title entry points and their interfaces, leaving other
    # graphs (capture, custom effects, nonstandard PCM) fully operational.
    for pc in ('828B07A8 bl 0x828B0438', '828B07D8 vmulfp128', '828B08E4 bl 0x828B0438',
               '828AF38C bl 0x828B31C0', '828AF3B8 bl 0x821A0B90'):
        if routes.count('// ' + pc) != 1:
            raise RuntimeError('Unexpected mix routine at ' + pc)
    routes = '''#include <cstdint>
extern "C" bool GammaPcRoute(uint32_t,uint32_t,uint32_t,uint32_t);
extern "C" bool GammaPcSubmit(uint32_t,uint32_t,uint32_t*);
''' + routes
    point = 'PPC_FUNC(__imp__sub_828B05C0) {'
    routes = one(routes, point, point + '''
    if (GammaPcRoute(uint32_t(ctx.r[3]), uint32_t(ctx.r[4]), uint32_t(ctx.r[5]), uint32_t(ctx.r[13]))) {
        ctx.r[3] = 0;
        return;
    }''')
    routes = hook(routes, '828AF370', 'GammaPcSubmit(uint32_t(ctx.r[3]), uint32_t(ctx.r[4]), &result)',
                  'uint32_t result', one)
    point = '#include "pc_locks.hpp"'
    client = one(client, point, point + '\n' + source(here/'mixer_pc.hpp').removeprefix('#pragma once\n')
                 + '\n' + source(here/'mixer_pc.inc') + '\n' + source(here/'mixer_pc.pcm.inc')
                 + '\n' + source(here/'mixer_pc.graph.inc')
                 + '\n' + source(here/'mixer_pc.effects.inc')
                 + '\n' + source(here/'mixer_pc.direct.inc') + '''
namespace gamma16 {
static uint32_t CategoryMask(uint32_t, uint32_t);
static uint32_t CategoryGain(uint32_t, uint32_t);
}
namespace gamma_mixer {
extern "C" bool GammaPcPcm(unsigned state, unsigned* consumed) {
    return pcm::process(state,*consumed);
}
static void notifyLoop(PPCContext& ctx, uint32_t notify, uint32_t owner, uint32_t data) {
    PPCContext callback=ctx;
    const uint32_t frame=uint32_t(ctx.r[1])-112;
    W32(frame,uint32_t(ctx.r[1]));
    W32(frame+80,owner); W32(frame+84,data); W32(frame+88,0);
    callback.r[1]=frame;
    kernel::CallGuest(callback, notify, {frame+80});
}
extern "C" bool GammaPcEffects(PPCContext& ctx, unsigned mode) {
    const uint32_t pcr = uint32_t(ctx.r[13]);
    auto invoke = [&](uint32_t fn, std::initializer_list<uint32_t> args) {
        return uint32_t(kernel::CallGuest(ctx, fn, args));
    };
    uint32_t result;
    if (mode == 0) {
        const uint32_t entry=uint32_t(ctx.r[4]), slot=uint32_t(ctx.r[5]);
        if ((R8(entry+5)&1) && (R8(entry+6)&7)==4 && R32(R32(R32(entry))+24)==0x828B9D28u) {
            auto loop = [&](uint32_t notify, uint32_t owner, uint32_t data) {
                notifyLoop(ctx, notify, owner, data);
            };
            if (pcm::stream(R32(entry),R32(slot),pcr,invoke,loop)) {
                ctx.r[3]=0;
                return true;
            }
        }
        if (!runProcessor(entry,slot,pcr,invoke,result)) return false;
    } else result = effects(uint32_t(ctx.r[3]),uint32_t(ctx.r[4]),pcr,mode==2,invoke);
    ctx.r[3] = result;
    return true;
}
static bool dispatch(PPCContext& ctx, uint32_t mixer) {
    auto invoke = [&](uint32_t fn, uint32_t object) {
        if (fn==0x828DED58u) {
            auto fallback = [&](uint32_t method, std::initializer_list<uint32_t> args) {
                return uint32_t(kernel::CallGuest(ctx,method,args));
            };
            auto loop = [&](uint32_t notify, uint32_t owner, uint32_t data) {
                notifyLoop(ctx, notify, owner, data);
            };
            uint32_t result;
            if (directVoice(mixer,object,uint32_t(ctx.r[13]),fallback,loop,result)) return result;
        }
        return uint32_t(kernel::CallGuest(ctx, fn, {object}));
    };
    auto volume = [](uint32_t handle, uint32_t owner) {
        if (int32_t(gamma16::CategoryMask(handle, owner+140)) < 0) return;
        for (unsigned i=0; i<2; ++i) {
            if ((kernel::R32(owner+140) & (1u<<i)) &&
                int32_t(gamma16::CategoryGain(i, owner+132+4*i)) < 0) break;
        }
    };
    return runGraph(mixer, uint32_t(ctx.r[13]), invoke, volume);
}
} // namespace gamma_mixer
''')
    for method in ('Mask', 'Gain'):
        start = 'static uint64_t Mix' + method + '(PPCContext& ctx,const kernel::Args& a) {'
        idx = client.index(start)
        old = client[idx:client.index('\n}', idx)]
        body = old[len(start):].replace('a[0]', 'index').replace('a[1]', 'output')
        client = one(client, old, start + '\n    return Category' + method + '(a[0],a[1]);\n}\n'
                     + 'static uint32_t Category' + method + '(uint32_t index, uint32_t output) {' + body)
    client = one(client, '''    auto c = find(a[0]);
    uint32_t samples = a[1];''', '''    return SubmitPacket(a[0], a[1]);
}
static uint32_t SubmitPacket(uint32_t handle, uint32_t samples) {
    auto c = find(handle);''')
    if 'G3 PCM trace start packet' in client:
        client = one(client, 'LOGR("G3 PCM trace start packet %u lr=%08x first=%08x stack=%08x",c->packets,uint32_t(ctx.lr),samples,uint32_t(ctx.r[1]));',
                     'LOGR("G3 PCM trace start packet %u Windows output=%08x",c->packets,samples);')
    client = one(client, '        sub_828BBA18(cycle,base);',
                 '        gamma_mixer::swapLists(mixer,pcr);')
    client = one(client, '        job.r[3]=mixer; sub_828BBA18(job,g_base);',
                 '        gamma_mixer::swapLists(mixer,uint32_t(ctx.r[13]));\n        auto& job=contextForCallback();')
    client = one(client, 'sub_828BBB88(cycle,base);',
                 'if(!gamma_mixer::dispatch(cycle,mixer))sub_828BBB88(cycle,base);')
    client = one(client, 'sub_828BBB88(job,g_base);',
                 'if(!gamma_mixer::dispatch(job,mixer))sub_828BBB88(job,g_base);')
    # No per-packet guest frame on the Windows worker + master path. Retain
    # the exact two caller frames when an optional title callback needs them.
    client = one(client, '''    const auto sp=uint32_t(ctx.r[1])-192;
    W32(sp,uint32_t(ctx.r[1]));
    PPCContext job=ctx;
    job.r[1]=sp;
    job.lr=0;''', '''    PPCContext saved;
    bool initialized=false;
    auto contextForCallback=[&]() -> PPCContext& {
        if(!initialized){
            const auto caller=uint32_t(ctx.r[1])-0x50;
            W32(caller,uint32_t(ctx.r[1]));
            W32(caller-192,caller);
            saved=ctx;
            saved.r[1]=caller-192;
            saved.r[3]=mixer;
            saved.lr=0;
            initialized=true;
        }
        return saved;
    };''')
    client = one(client, '                    if(mix){\n                        PPCContext call=ctx;',
                 '                    if(mix && !gamma_pc::MixCycle(ctx,mix)){\n                        PPCContext call=ctx;')
    client = one(client, 'if(!gamma_pc::MixCycle(call,mix))sub_828BC518(call,g_base);',
                 'sub_828BC518(call,g_base);')
    client = one(client, '''            job.r[3]=mixBus;
            sub_828DD508(job,g_base);
            result=uint32_t(job.r[3]);''', '''            if (!gamma_mixer::master(mixBus,result)) {
                auto& job=contextForCallback();
                job.r[3]=mixBus;
                sub_828DD508(job,g_base);
                result=uint32_t(job.r[3]);
            }''')
    client = one(client, 'CallGuest(job,send,{mixBus})', 'CallGuest(contextForCallback(),send,{mixBus})')
    client = one(client, '    sub_828C0920(job,g_base);',
                 '    if(!gamma_mixer::publishCounters())sub_828C0920(contextForCallback(),g_base);')
    # The branch at 828BC604 skips the processed-voice counter on HRESULT < 0.
    client = one(client, 'if(int32_t(result)<0)AtomicAdd32(0x8307dd98u,1);',
                 'if(int32_t(result)>=0)AtomicAdd32(0x8307dd98u,1);')
    jobs['ppc65'] = put('mixer_pc_routes.cpp', routes)
    jobs['ppc66'] = put('mixer_pc_pcm.cpp', pcm)
    jobs['ppc67'] = put('mixer_pc_effects.cpp', effects)
    jobs['+client'] = put('mixer_pc_client.cpp', client)
    measure(here, jobs, source, put, one)
