// XAudioQueryDriverPerformance, kernel ordinal 509. USA 828B39C0 requests
// only selector 0. Other console processing units have no measured data here.
extern "C" uint64_t GammaAudioSnapshot(uint64_t* values);
KERNEL_EXPORT(0x1FD, XAudioQueryDriverPerformance) {
    if (a[1] != 0) return static_cast<uint32_t>(E_NOTIMPL);
    uint64_t values[6];
    static_assert(sizeof(values) == 48);
    const uint32_t dest = a[0];
    // Validate before consuming the current interval. A short, protected or
    // misaligned destination must not lose the next valid measurement.
    if ((dest & 7) || !TileSpan(dest, sizeof(values), true)) return static_cast<uint32_t>(E_POINTER);
    const uint64_t frequency = GammaAudioSnapshot(values);
    for (unsigned i=0; i<6; ++i) W64(dest+8*i, values[i]);
    return frequency; // final r3 left by KeQueryPerformanceFrequency
}
