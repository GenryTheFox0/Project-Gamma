from pathlib import Path
here=Path(__file__).parent
def native_services(audio,client,pad,host,one):
    # Only the Windows output thread touches the hardware queue.
    audio=one(audio,'struct Device {',(here/'win_audio.inc').read_text(encoding="utf-8")+'\nstruct Device {\n    PlaybackSignal signal;')
    audio=one(audio,'d->x2->CreateSourceVoice(&d->voice, &f.Format)','d->x2->CreateSourceVoice(&d->voice,&f.Format,0,XAUDIO2_DEFAULT_FREQ_RATIO,&d->signal)')
    audio=one(audio,'uint32_t QueuedBuffers() {','''void WaitPlayback() {
    HANDLE ready=nullptr;
    {
        std::lock_guard lock(g_lock);
        if(g_device)ready=g_device->signal.ready;
    }
    // A stopped device does not call OnBufferEnd. Wake periodically to
    // service shutdown without spinning, polling the voice or touching PPC.
    if(ready)WaitForSingleObject(ready,16);else Sleep(1);
}
uint32_t QueuedBuffers() {''')
    client='namespace audio { void WaitPlayback(); }\n'+client
    client=one(client,'        if (!next) std::this_thread::sleep_for(1ms);','''        if(!next){
            if(audio::QueuedBuffers()>=kQueue)audio::WaitPlayback();
            else std::this_thread::sleep_for(1ms);
        }''')
    client=client.replace('Native16 PCM','GAMMA Windows audio')
    host=one(host,'    if(photo::Message(msg,wp,lp))return 1;','''    if(photo::Message(msg,wp,lp)){
        if(msg==WM_KEYDOWN && (wp==VK_ESCAPE||wp==VK_F4||wp=='H')){
            gamma_pc::ClearKeys();
            PostMessageW(hwnd,WM_APP+0x4B,0,0);
        }
        return 1;
    }''')
    host=one(host,'#include "coop/photo.h"','#include "coop/photo.h"\n#include "pc_host.h"')
    audio='#include "coop/settings.h"\n'+audio
    audio=one(audio,'    XAUDIO2_BUFFER b{};',"""    const auto volume=gamma_menu::AudioGain();
    if(d.last_gain!=volume && SUCCEEDED(d.voice->SetVolume(volume))) d.last_gain=volume;
    XAUDIO2_BUFFER b{};""")
    audio=one(audio,'    PlaybackSignal signal;','    PlaybackSignal signal;\n    float last_gain=-1;')
    return audio,client,pad,host
