// Decode directly into the next unused Windows voice buffer. No second
// interleaved buffer and no copying a block to a separate emulated queue.
bool SubmitPlanes(const uint8_t* src,bool muted,float& peak) {
    std::lock_guard lock(g_lock);
    if(!g_device || !src)return false;
    auto& d=*g_device;
    XAUDIO2_VOICE_STATE q{};
    d.voice->GetState(&q,XAUDIO2_VOICE_NOSAMPLESPLAYED);
    if(q.BuffersQueued>=kRing-1)return false;
    constexpr uint32_t count=256;
    static_assert(kMaxFrames>=count && kChannels==6);
    float* dest=NextSlot(d);
    peak=gamma_audio::decode(src,dest,count);
    gamma_media::Write(dest,count);
    const auto& m=d.output_matrix;
    d.headroom.process(dest,count,m.data(),uint32_t(m.size()/kChannels));
    // Muting test runs happens after the real conversion and dynamics.
    if(muted)std::fill_n(dest,count*kChannels,0.f);
    if(!Queue(d,dest,count)){
        d.next=(d.next+kRing-1)%kRing;
        return false;
    }
    return true;
}
