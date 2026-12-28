// Once EoR has supplied the first valid texture, the PC queue is the
// clock. Hold only the title's double-buffered presentation contract.
extern "C" void sub_82662CE0(PPCContext&,uint8_t*);
extern "C" void sub_82662DF0(PPCContext&,uint8_t*);
extern "C" void sub_82662FF8(PPCContext&,uint8_t*);
bool Tick(PPCContext& ctx,uint8_t* base){
    if(!owned.load(std::memory_order_acquire))return false;
    const auto obj=uint32_t(ctx.r[3]),target=uint32_t(ctx.r[4]);
    if(!obj||!mem::IsCommitted(obj+92))return false;
    const auto player=kernel::R32(obj+88);
    std::lock_guard lock(guard);
    if(!stream||!clip||!player||stream->player!=player||stream->shown<0||stream->period<=0||!stream->frames)return false;
    auto& video=*stream;
    const uint64_t queued=clip->queued.load(std::memory_order_acquire);
    // Allow room for the audio buffers queued ahead of the DAC.
    const auto pending=uint64_t(audio::QueuedBuffers())*256;
    const auto heard=queued>pending?queued-pending:0;
    const uint32_t number=uint32_t(std::min<int64_t>(video.frames-1,int64_t(heard/(48000.*video.period))));
    if(heard>=clip->frames() && number==video.shown && video.done){
        LOGR("GAMMA PC movie complete: %lld frames, %llu audio frames",(long long)video.frames,(unsigned long long)clip->frames());
        owned=false;gamma_media::Stop();clip.reset();ctx.r[3]=0;return true;
    }
    const auto sp=uint32_t(ctx.r[1]);
    if(sp<0x20000||!mem::IsCommitted(sp-256))return false;
    PPCContext call=ctx;
    call.r[1]=sp-256;call.lr=0;
    kernel::W32(sp-256,sp);
    kernel::W32(obj+92,kernel::R32(obj+92)+1);
    call.r[3]=obj+32;call.r[4]=target;
    if(number<=video.shown){
        sub_82662FF8(call,base);
    }else{
        const auto info=sp-128;
        call.r[4]=info;
        sub_82662CE0(call,base);
        const Surface next{player,kernel::R32(info),kernel::R32(info+4),kernel::R32(info+8)};
        const auto good=video.copy(next,number,video.decoder->width,video.decoder->height,base);
        call.r[3]=obj+32;call.r[4]=target;
        sub_82662DF0(call,base);
        if(!good){
            LOGR("GAMMA PC movie: lost the frame surface %u",number);
            owned=false;gamma_media::Stop();clip.reset();
            ctx.r[3]=0;return true;
        }
    }
    ctx.r[3]=1;return true;
}
