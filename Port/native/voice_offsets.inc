// Bit offsets are relative to the current source buffer, including the
// 32-bit packet header. A seek discards any initial partial frame.
KERNEL_EXPORT(0x237, XMASetInputBufferReadOffset) {
    std::lock_guard lock(g_lock);
    Context* c=Find(a[0]);
    if(!c||!c->decoder)return kFail;
    const auto offset=a[1]&0x03ffffffu;
    if(offset && uint64_t(offset)>=uint64_t(c->packets[c->current])*kPacketBits)return kFail;
    c->packet=offset/kPacketBits;
    c->bit=offset%kPacketBits;
    c->pcm.clear();c->pcm_at=0;c->decoder->Jump();
    return kOk;
}
KERNEL_EXPORT(0x238, XMAGetInputBufferReadOffset) {
    std::lock_guard lock(g_lock);
    Context* c=Find(a[0]);
    return c?(c->packet*kPacketBits+c->bit)&0x03ffffffu:0;
}
