from pathlib import Path
here=Path(__file__).parent
def mixer(audio,client,one):
    audio=one(audio,'void Queue(Device& d, const float* slot, uint32_t frames) {','bool Queue(Device& d, const float* slot, uint32_t frames) {')
    audio=one(audio,'    d.voice->SubmitSourceBuffer(&b);','    return SUCCEEDED(d.voice->SubmitSourceBuffer(&b));')
    point='void Submit(const float* samples, uint32_t frames) {'
    audio=one(audio,point,(here/'mixer_stream.inc').read_text()+'\n'+point)
    client=one(client,'#include "kernel/exports.h"','''#include "kernel/kernel.h"
#include "win_gamepad.h"
namespace audio { bool SubmitPlanes(const uint8_t*, bool, float&); }
extern "C" void sub_828BC518(PPCContext&,uint8_t*);''')
    client=one(client,'    uint32_t callback, wrapper, id, packets = 0;','    uint32_t callback=0, wrapper=0, id=0, packets=0;')
    client=one(client,'                CallGuest(ctx,client->callback,{client->wrapper});','''                if(client->callback==0x828DD248u) {
                    // USA audio service fetches the FMOD output object from
                    // 83080000-8816. Its wrapper argument is unused.
                    auto mix=R32(0x8307dd90u);
                    if(mix){
                        PPCContext call=ctx;
                        const uint32_t sp=uint32_t(ctx.r[1])-0x50;
                        W32(sp,uint32_t(ctx.r[1]));
                        call.r[1]=sp;call.lr=0;call.r[3]=mix;
                        sub_828BC518(call,g_base);
                    }
                } else CallGuest(ctx,client->callback,{client->wrapper});''')
    client=one(client,'''    c->wrapper = mem::AllocSystem(4);
    if (!c->wrapper) return kUnavailable;
    W32(c->wrapper,data);''','''    if(callback!=0x828DD248u){
        c->wrapper=mem::AllocSystem(4);
        if(!c->wrapper)return kUnavailable;
        W32(c->wrapper,data);
    }''')
    client=one(client,'''    Pcm pcm;
    const float peak = ConvertPcm([samples](unsigned offset){return R32(samples+offset);},pcm);''','''    static const bool muted=std::getenv("GAMMA_QA_MUTE")!=nullptr;
    float peak=0.f;
    if(!audio::SubmitPlanes(static_cast<const uint8_t*>(HostPtr(samples)),muted,peak))return kUnavailable;''')
    client=one(client,'''    if (std::getenv("GAMMA_QA_MUTE")) pcm.fill(0.0f);
    audio::Submit(pcm.data(),kFrames);''','')
    # Convert the title-facing driver entry points to directly linked PC
    # functions. Keep a compatible signature only at the translated boundary.
    entry=[('1F3','XAudioRegisterRenderDriverClient','StartMix'),('1F4','XAudioUnregisterRenderDriverClient','EndMix'),
           ('1F5','XAudioSubmitRenderDriverFrame','SubmitMix'),('1F7','XAudioGetVoiceCategoryVolumeChangeMask','MixMask'),
           ('1F8','XAudioGetVoiceCategoryVolume','MixGain')]
    for code,old,new in entry:
        client=one(client,'KERNEL_EXPORT(0x'+code+', '+old+') {','static uint64_t '+new+'(PPCContext& ctx,const kernel::Args& a) {')
    client+='\nnamespace gamma_pc {\n'+''.join('void '+name+'(PPCContext& ctx,uint8_t*){ctx.r[3]=gamma16::'+name+'(ctx,kernel::Args{ctx});}\n' for code,old,name in entry)+'}\n'
    client=one(client,'namespace gamma16 {','#include "pc_locks.hpp"\n'+(here/'voice_cycle.inc').read_text().replace('#include "voice_events.inc"',(here/'voice_events.inc').read_text())+'\nnamespace gamma16 {')
    client=one(client,'                        sub_828BC518(call,g_base);','                        if(!gamma_pc::MixCycle(call,mix))sub_828BC518(call,g_base);')
    return '#include "media_sound.h"\n'+audio,client
