// Owned by the Windows audio endpoint. A render callback only signals
// consumption. All game callbacks remain on the title's mixer thread.
struct PlaybackSignal final : IXAudio2VoiceCallback {
    HANDLE ready=CreateEventW(nullptr,FALSE,FALSE,nullptr);
    ~PlaybackSignal(){ if(ready)CloseHandle(ready); }
    void STDMETHODCALLTYPE OnBufferEnd(void*) noexcept override {if(ready)SetEvent(ready);}
    void STDMETHODCALLTYPE OnVoiceProcessingPassStart(UINT32) noexcept override {}
    void STDMETHODCALLTYPE OnVoiceProcessingPassEnd() noexcept override {}
    void STDMETHODCALLTYPE OnStreamEnd() noexcept override {}
    void STDMETHODCALLTYPE OnBufferStart(void*) noexcept override {}
    void STDMETHODCALLTYPE OnLoopEnd(void*) noexcept override {}
    void STDMETHODCALLTYPE OnVoiceError(void*,HRESULT) noexcept override {if(ready)SetEvent(ready);}
};