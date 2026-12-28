"""Local sound cues. Files live under Gamma/Assets/Audio alongside the PC art."""
def adapt(here,jobs,source,put,one):
    path=jobs['audio/xaudio2']
    audio=source(path)
    audio='#include "paths.h"\n#include <fstream>\n'+audio
    audio=one(audio,'struct Device {',source(here/'next/chime.inc')+'''
struct Device {
    AwardCue cues[3];
    ~Device(){for(auto& x:cues)x.close();}
''')
    audio=one(audio,'    g_device = d.release();','''    cueStyle=std::min<unsigned>(GetPrivateProfileIntW(L"PC",L"AchievementSound",1,gamma_paths::profile().c_str()),2);
    cueMuted=std::getenv("GAMMA_QA_MUTE")!=nullptr;
    const auto folder=gamma_paths::assets()/L"Audio";
    d->cues[0].open(d->x2.Get(),folder/L"Classic.wav");
    d->cues[1].open(d->x2.Get(),folder/L"Unlock.wav");
    d->cues[2].open(d->x2.Get(),folder/L"Legend.wav");
    g_device = d.release();''')
    audio=one(audio,'void WaitPlayback() {','''int AwardSound(){return cueStyle.load();}
void PlayAwardSound(bool rare){
    const int style=cueStyle.load();
    if(!style||gamma_menu::AudioGain()<=0)return;
    std::lock_guard lock(g_lock);
    if(!g_device)return;
    unsigned index=style==1?0u:rare?2u:1u;
    if(!g_device->cues[index].voice)index=1;
    const float gain=cueMuted?0.f:.53f*gamma_menu::AudioGain();
    const bool submitted=g_device->cues[index].play(gain);
    if(cueMuted)LOGR("PC sound: award cue=%u queued=%d muted=1",index+1,int(submitted));
}
void NextAwardSound(){
    auto next=(cueStyle.load()+1)%3;
    const wchar_t* text=next==0?L"0":next==1?L"1":L"2";
    if(!WritePrivateProfileStringW(L"PC",L"AchievementSound",text,gamma_paths::profile().c_str()))return;
    cueStyle=next;
    PlayAwardSound(false);
}
void WaitPlayback() {''')
    audio=one(audio,'    if(d.last_gain!=volume && SUCCEEDED(d.voice->SetVolume(volume))) d.last_gain=volume;','''    if(d.last_gain!=volume && SUCCEEDED(d.voice->SetVolume(volume))){
        d.last_gain=volume;
        for(auto& x:d.cues)if(x.voice)x.voice->SetVolume(cueMuted?0.f:.53f*volume);
    }''')
    jobs['audio/xaudio2']=put('pc_chime.cpp',audio)
    ui=source(jobs['+awards'])
    ui='namespace audio {int AwardSound();void PlayAwardSound(bool);void NextAwardSound();}\n'+ui
    ui=one(ui,'        if(!toast){','        const bool starting=!toast;\n        if(starting){')
    ui=one(ui,'        const auto& a=*it;','''        const auto& a=*it;
        if(starting)audio::PlayAwardSound(a.gamerscore>=50 || count==all.size());''')
    ui=one(ui,"        case VK_UP:case 'W':pick(selected-1);break;","""        case 'T':audio::NextAwardSound();break;
        case VK_UP:case 'W':pick(selected-1);break;""")
    ui=one(ui,'        else if(down&input::kA)key(VK_RETURN);','''        else if(down&input::kA)key(VK_RETURN);
        else if(down&input::kY)key('T');''')
    ui=one(ui,'        const char* key=pad?"B":"Esc";','''        const int sound=audio::AwardSound();
        Text caption=Text(tr("Sound","Звук","Sonido","Som","Son"))+"  "+
             (sound==0?tr("Off","Выкл.","No","Não","Non"):sound==1?tr("Classic","Классика","Clásico","Clássico","Classique"):"Project IV");
        if(c.over(855,826,338,52))c.box(855,829,338,47,alpha(acid,.16f),6);
        c.hint(868,837,pad?"Y":"T",caption.c_str());
        if(c.click(855,826,338,52))audio::NextAwardSound();
        const char* key=pad?"B":"Esc";''')
    jobs['+awards']=put('pc_chime_ui.cpp',ui)
