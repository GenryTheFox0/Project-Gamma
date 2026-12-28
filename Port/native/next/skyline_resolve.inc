// The distant city and the late particles share the same 4x EDRAM layout.
// Only a complete 640x360 -> 640x360 colour resolve on the expanded target
// needs the 2x2 sample footprint. Do not rely on an address or draw number.
static bool GammaSkylineResolve(const State& s, const Target& src, const ResolveArgs& r) {
    return r.source == 0 && r.dst_format == 6 && r.dst_faces == 1 &&
           r.dst_pitch == 640 && r.dst_height == 360 && !r.dst_x && !r.dst_y &&
           !r.rect.x1 && !r.rect.y1 && r.rect.x2 == 640 && r.rect.y2 == 360 &&
           !src.depth && src.surface.base == 1024 && src.samples == 1 &&
           src.width == 1280 && src.height == 720 && GammaParticlePass(s);
}
