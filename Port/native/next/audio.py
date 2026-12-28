"""Opt-in extension for the USA PCM16 voice. Apply just after mixer_pc.adapt.

The existing unit-clock converter still serves the active 48 kHz ring.
Extend its admission checks only for the two verified 5.1 interpolation
targets, source initialization, fades, repeats, completion and loop events.
"""


def extend(client, root, source, one):
    head = 'inline bool process(uint32_t state, uint32_t& consumed) {'
    client = one(client, head, 'inline bool unitClock(uint32_t state, uint32_t& consumed) {')
    marker = '// 828B9D28 active PCM stream.'
    first = client.index(marker)
    last = client.index('template<class Invoke, class Loop>',first)
    client = one(client, client[first:last], source(root / 'audio_rate.inc') + '''
inline bool process(uint32_t state, uint32_t& consumed) {
    return unitClock(state,consumed) || rate::process(state,consumed);
}

// 828B9D28. A loop may send notifications to the title. Keep its dynamic
// owner and use the single-send shortcut only for a steady, unhooked ring.
''')
    start = client.index('        if (!target || R8(voice+172)!=9')
    end = client.index('        W8(target+13, speakers);',start)
    old = client[start:end]
    if 'ringOnly' not in old or '0x828daff8u' not in old or 'next-R32(head+8)' not in old:
        raise RuntimeError('Unexpected PCM stream checks')
    client = one(client, old, '''        const unsigned flags=R8(voice+172);
        if (!target || !(flags&1u) || flags>15 || (ringOnly && flags!=9) ||
            R8(voice+56)!=speakers || R8(target+5)<speakers || R32(target+8)!=48000 ||
            R32(target+16)!=48000 || !rate::choose(state)) return false;
        item=active();
        if (!item) return false;
        const auto repeats=R32(item+16);
        ring=repeats==UINT32_MAX && R32(voice+180)==0;
        if (ringOnly && !ring) return false;
        const auto cursor=R8(item+117) || R32(voice+272) ? R32(voice+120) : R32(item+28);
        const auto limit=R32(item+(repeats?24:32));
        if (cursor>=limit || (repeats && (R32(item+20)>=limit || limit>R32(item+32)))) return false;
        if ((flags&2u) && (!R32(voice+16) || !R32(R32(voice+16)+84))) return false;
''')
    client = one(client, '''        start(item);
    }
    AtomicAdd32(0x8307ddb0u,1);''', '''        if (flags&2u) {
            const auto initial=R32(voice+112);
            W32(state+40,initial);
            W32(state+36,initial);
            // Reset just the interpolation history of the newly started
            // voice. The output packet is produced by the real converter.
            for (unsigned c=0;c<speakers;++c) W32(state+52+4*c,0);
            W32(state+48,0);
            invoke(R32(R32(voice+16)+84),{voice+16,2,0});
        }
        if (R8(voice+172)&4u) {
            const auto remaining=uint16_t(R16(voice+174)-1u);
            W16(voice+174,remaining);
            const float targetGain=remaining?readGain(g_base+state+40)*.5f:0.f;
            W32(state+40,std::bit_cast<uint32_t>(targetGain));
        }
    }
    AtomicAdd32(0x8307ddb0u,1);
    {
        Guard lock(pcr);
        item=active();
        if (item) start(item);
    }''')
    return client


def adapt(here, jobs, source, put, one):
    source_unit = source(jobs['+client'])
    adapted = extend(source_unit, here / 'next', source, one)
    jobs['+client'] = put('audio_extended_client.cpp', adapted)
