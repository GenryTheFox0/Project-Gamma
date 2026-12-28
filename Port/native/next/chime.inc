// Owned SFX: one short XAudio2 source per installed WAV. Parse once
// before playback, without touching music, dialogue or the gameplay ring.
struct AwardCue {
    IXAudio2SourceVoice* voice=nullptr;
    std::vector<uint8_t> bytes;
    unsigned offset=0,len=0;
    void open(IXAudio2* x2, const std::filesystem::path& path) {
        std::ifstream in(path,std::ios::binary|std::ios::ate);
        if(!in||in.tellg()<44||in.tellg()>4*1024*1024)return;
        bytes.resize(size_t(in.tellg()));in.seekg(0);
        if(!in.read(reinterpret_cast<char*>(bytes.data()),std::streamsize(bytes.size())))return;
        auto at=[&](size_t pos,const char* tag){return !memcmp(bytes.data()+pos,tag,4);};
        auto word=[&](size_t pos){uint32_t x;memcpy(&x,bytes.data()+pos,4);return x;};
        if(!at(0,"RIFF")||!at(8,"WAVE")||uint64_t(word(4))+8!=bytes.size())return;
        WAVEFORMATEX fmt{};
        for(size_t p=12;p+8<=bytes.size();){
            const auto n=word(p+4);
            if(n>bytes.size()-p-8)return;
            if(at(p,"fmt ")&&n>=16)memcpy(&fmt,&bytes[p+8],16);
            if(at(p,"data")){offset=unsigned(p+8);len=n;}
            p+=8+n+(n&1);
        }
        if(!len || fmt.wFormatTag!=WAVE_FORMAT_PCM||fmt.nChannels!=2||fmt.wBitsPerSample!=16||
           fmt.nBlockAlign!=4 || (len&3)||fmt.nSamplesPerSec<8000||fmt.nSamplesPerSec>96000||
           fmt.nAvgBytesPerSec!=fmt.nSamplesPerSec*4)return;
        if(FAILED(x2->CreateSourceVoice(&voice,&fmt)))return;
        if(FAILED(voice->Start())){voice->DestroyVoice();voice=nullptr;}
    }
    void close(){if(voice)voice->DestroyVoice();voice=nullptr;}
    bool play(float gain) {
        if(!voice)return false;
        XAUDIO2_VOICE_STATE state{};
        voice->GetState(&state,XAUDIO2_VOICE_NOSAMPLESPLAYED);
        if(state.BuffersQueued){voice->Stop();voice->FlushSourceBuffers();}
        XAUDIO2_BUFFER buf{};
        buf.Flags=XAUDIO2_END_OF_STREAM;
        buf.pAudioData=bytes.data()+offset;
        buf.AudioBytes=len;
        if(FAILED(voice->SetVolume(gain))||FAILED(voice->SubmitSourceBuffer(&buf)))return false;
        return SUCCEEDED(voice->Start());
    }
};
static std::atomic<int> cueStyle{1};
static std::atomic<bool> cueMuted{false};
