// The XDK 21256.3 symbols identify the driver query as a void function of
// (XAUDIODRVPERFCOUNTER*, DWORD). Both local symbols builds have the same
// layout. Selector 0 records two processing spans per output packet, with
// hardware wait excluded. Windows times PCM preparation and speaker dynamics.
#include <chrono>
namespace gamma_mixer {
struct DriverCounter {
    static constexpr uint64_t frequency = 50000000; // title KeQueryPerformanceFrequency
    using Tick = std::chrono::duration<uint64_t, std::ratio<1, frequency>>;
    static uint64_t now() {
        return std::chrono::duration_cast<Tick>(std::chrono::steady_clock::now().time_since_epoch()).count();
    }

    void start() {
        std::lock_guard lock(mutex);
        reset(now());
    }
    void packet(uint64_t begin, uint64_t middle, uint64_t end) {
        if (begin > middle || middle > end) return;
        std::lock_guard lock(mutex);
        add(middle - begin);
        add(end - middle);
    }
    uint64_t take(uint64_t* values) {
        std::lock_guard lock(mutex);
        const auto at = now();
        values[0] = count ? minimum : 0;
        values[1] = count ? sum / count : 0;
        values[2] = maximum;
        values[3] = since && at >= since ? at-since : 0;
        values[4] = frequency;
        values[5] = count;
        reset(at);
        return frequency;
    }
private:
    std::mutex mutex;
    uint64_t since = 0, count = 0, sum = 0, minimum = UINT64_MAX, maximum = 0;
    void reset(uint64_t at) {
        since = at;
        count = sum = maximum = 0;
        minimum = UINT64_MAX;
    }
    void add(uint64_t span) {
        minimum = std::min(minimum, span);
        maximum = std::max(maximum, span);
        sum += span;
        ++count;
    }
};
static DriverCounter outputTiming;
} // namespace gamma_mixer

extern "C" uint64_t GammaAudioSnapshot(uint64_t* values) {
    return gamma_mixer::outputTiming.take(values);
}
