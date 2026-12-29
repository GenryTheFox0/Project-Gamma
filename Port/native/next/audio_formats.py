"""Adapt the 5.1 endpoint and FMOD's PCM ring without replacing libav.

Apply after next.audio.adapt and before desktop_link.apply. The original
import sites remain available for other drivers and for the static linker.
"""


def _xma(unit, helpers, body, one):
    unit = '#include <cstdlib>\n' + helpers + '\n' + unit
    tag = 'void Run(Context& c) {'
    unit = one(unit,tag,'uint8_t* pcmOutput(const Context&);\n'+tag)
    tag = '    uint32_t bytes = c.blocks * kBlockBytes;'
    unit = one(unit,tag,tag+'\n    auto* ring=pcmOutput(c);')
    start = unit.index('        // a stereo subframe wraps past the end of an odd block count')
    end = unit.index('        c.pcm_at += samples;',start)
    old = unit[start:end]
    if old.count('W16(c.output + offset,') != 1:
        raise RuntimeError('Unexpected XMA ring writer')
    unit = one(unit,old,'''        if (ring) {
            gamma_formats::subframe(ring,c.blocks,c.write,c.pcm.data()+c.pcm_at,c.channels);
            static const bool trace=std::getenv("GAMMA_QA_MUTE")!=nullptr;
            if (trace) {
                static std::atomic_flag seen[2]{};
                if (!seen[c.channels-1].test_and_set())
                    LOGR("GAMMA PC XMA: native PCM16 writer, channels=%u",c.channels);
            }
        } else {
''' + ''.join('    '+line+'\n' for line in old.splitlines()) + '        }\n')
    return unit + '\n' + body


def _status(unit,one):
    start='// 827A9FBC bl 0x821A06C0'
    end='// 827A9FF0 cmp r24, r28, r27'
    region=unit[unit.index(start):unit.index(end)]
    if any(region.count(f'ppc_import(ctx, base, {n})')!=1 for n in (218,217,216,215)):
        raise RuntimeError('Unexpected XMA snapshot arguments')
    unit=one(unit,start,'''if (GammaXmaPositions(uint32_t(r3),&r26,&r28,&r27,&r3)) {
        lr=0x827A9FF0ull;
        PPC_SPILL;
        goto gamma_xma_ready;
    }
    '''+start)
    unit=one(unit,end,'gamma_xma_ready:\n    '+end)
    return '''#include <cstdint>
extern "C" bool GammaXmaPositions(uint32_t,uint64_t*,uint64_t*,uint64_t*,uint64_t*);
''' + unit


def _read(unit,one):
    at='// 827AACE4 cmpi cr6, r11, 1'
    if unit.count('loc_827AAD90:')!=1 or unit.count('// 827AACDC lwz r11, 220(r29)')!=1 or \
       unit.count('// 827AACE0 lwz r31, 84(r1)')!=1:
        raise RuntimeError('Unexpected XMA PCM reader')
    unit=one(unit,at,'''if (GammaXmaCopyLane(uint32_t(r11),uint32_t(r25),ppc_ld32(PPC_DISP(r29,228)),
                         uint32_t(r28),uint32_t(r31),uint32_t(r5))) goto loc_827AAD90;
    '''+at)
    return '''#include <cstdint>
extern "C" bool GammaXmaCopyLane(uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t);
''' + unit


def _client(client,window,one):
    head='inline bool unitClock(uint32_t state, uint32_t& consumed) {'
    client=one(client,head,window+'''
inline bool unitClock(uint32_t state, uint32_t& consumed,const PacketInput* ready=nullptr) {''')
    start=client.index('    auto cursor=R32(state+8), end=R32(state+4);',client.index('inline bool unitClock('))
    end=client.index('    auto gain=readGain(g_base+state+36);',start)
    old=client[start:end]
    if old.count('const auto* src=g_base+address;')!=1 or old.count('fraction!=0xbf800000u')!=1:
        raise RuntimeError('Unexpected unit-clock converter')
    client=one(client,old,'''    const auto packet=ready?*ready:PacketInput{R32(state),R32(state+4),R32(state+8)};
    const auto start=R32(state+28), limit=R32(state+24), out=R32(state+20);
    const uint32_t fraction=R32(state+48);
    if (start>=limit || limit>frames || (fraction && fraction!=0xbf800000u) || !range(out,packetBytes))
        return false;
    const unsigned cursor=packet.cursor, available=packet.end-cursor, space=limit-start;
    const auto* src=packet.window(space,out);
    if (!src) return false;
    auto* dst=g_base+out+size_t(start)*4;
''')
    client=one(client,'W32(out+stride*c+4*(start+written),std::bit_cast<uint32_t>(sample*gain+0.f));',
               'ppc_st32(dst+size_t(c)*stride+4*written,std::bit_cast<uint32_t>(sample*gain+0.f));')
    client=one(client,'''        W32(state,R32(item+8));
        W32(state+4,limit);
        W32(state+8,std::min(cursor,limit));
        uint32_t consumed;
        if (!process(state,consumed)) consumed=invoke(0x828ca5a8u,{state});''','''        const PacketInput packet{R32(item+8),limit,std::min(cursor,limit)};
        W32(state,packet.origin);
        W32(state+4,packet.end);
        uint32_t consumed;
        const bool direct=unitClock(state,consumed,&packet);
        if (!direct) {
            // The slower path and callbacks require a complete public view.
            W32(state+8,packet.cursor);
            if (!rate::process(state,consumed)) consumed=invoke(0x828ca5a8u,{state});
        }''')
    client=one(client,'        if (R32(state+4)!=R32(state+8)) continue;',
               '        if (direct ? consumed!=packet.end-packet.cursor : R32(state+4)!=R32(state+8)) continue;')
    return client


def adapt(here,jobs,source,put,one):
    folder=here/'next'
    from gamma_workspace import build_root
    tree=build_root()/'source/xexrecomp_port/generated/game'
    helpers=source(folder/'audio_formats.hpp').removeprefix('#pragma once\n')
    endpoint=source(jobs['audio/xaudio2'])
    marker='using Microsoft::WRL::ComPtr;'
    endpoint=one(endpoint,marker,marker+'\n#include <cstdlib>\n'+helpers)
    endpoint=one(endpoint,'    peak=gamma_audio::decode(src,dest,count);','''    static_assert(count==256 && kChannels==6);
    peak=gamma_formats::unpack51(src,dest);
    static const bool traceFormat=std::getenv("GAMMA_QA_MUTE")!=nullptr;
    if (traceFormat) {
        static std::atomic_flag first{};
        if (!first.test_and_set()) LOGR("GAMMA PC output: SSSE3 5.1 interleave");
    }''')
    client=_client(source(jobs['+client']),source(folder/'audio_formats_window.inc'),one)
    xma=_xma(source(jobs['audio/xma']),helpers,source(folder/'audio_formats_xma.inc'),one)
    writer=source(jobs.get('ppc56',tree/'ppc_recomp.56.cpp'))
    reader=source(jobs.get('ppc57',tree/'ppc_recomp.57.cpp'))
    updated={'+client':client,'audio/xaudio2':endpoint,'audio/xma':xma,
             'ppc56':_status(writer,one),'ppc57':_read(reader,one)}
    for key,body in updated.items():
        jobs[key]=put('audio_formats_'+key.strip('+').replace('/','_')+'.cpp',body)
