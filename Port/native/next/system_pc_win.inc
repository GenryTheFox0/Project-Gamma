#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <bit>
#include <emmintrin.h>

namespace gamma_system {
// Relative waits use a private Windows timer. Only alertable waits need
// periodic delivery of the player's queued calls. A zero interval yields.
struct DelayTimer {
    HANDLE value;
    DelayTimer() {
        constexpr DWORD highResolution = 0x2;
        constexpr DWORD rights = TIMER_MODIFY_STATE | SYNCHRONIZE;
        value = ::CreateWaitableTimerExW(nullptr, nullptr, highResolution, rights);
        if (!value) value = ::CreateWaitableTimerExW(nullptr, nullptr, 0, rights);
    }
    DelayTimer(const DelayTimer&) = delete;
    DelayTimer& operator=(const DelayTimer&) = delete;
    ~DelayTimer() { if (value) ::CloseHandle(value); }

    void wait(int64_t ns) {
        LARGE_INTEGER relative;
        relative.QuadPart = -(1 + (ns - 1) / 100);
        if (value && ::SetWaitableTimer(value, &relative, 0, nullptr, nullptr, FALSE) &&
            ::WaitForSingleObject(value, INFINITE) == WAIT_OBJECT_0) return;
        std::this_thread::sleep_for(std::chrono::nanoseconds(ns));
    }
};

inline uint32_t delay(bool alertable, int64_t interval) {
    using namespace std::chrono;
    auto* thread = kernel::Current();
    kernel::SuspendPoint();
    if (alertable && kernel::RunApcs(*thread)) return kernel::kUserApc;
    if (!interval) {
        ::SwitchToThread();
        return kernel::kSuccess;
    }
    // The title's Sleep(INFINITE) passes INT64_MIN. Negating it, or
    // multiplying an arbitrary 100 ns count by 100 first, would overflow.
    const bool forever = interval == INT64_MIN;
    const auto start = duration_cast<nanoseconds>(steady_clock::now().time_since_epoch()).count();
    const uint64_t ticks = interval < 0 ? 0ull - uint64_t(interval)
        : uint64_t(std::max<int64_t>(0, interval - kernel::Now100ns()));
    const int64_t deadline = ticks > uint64_t(INT64_MAX - start) / 100
        ? INT64_MAX : start + int64_t(ticks * 100);
    constexpr int64_t pollNs = 2'000'000;
    if (forever && !alertable) {
        for (;;) ::Sleep(INFINITE);
    }
    for (;;) {
        const auto now = duration_cast<nanoseconds>(steady_clock::now().time_since_epoch()).count();
        if (!forever && deadline <= now) return kernel::kSuccess;
        const int64_t left = forever ? pollNs : deadline - now;
        thread_local DelayTimer timer;
        timer.wait(alertable ? std::min(pollNs, left) : left);
        if (alertable && kernel::RunApcs(*thread)) return kernel::kUserApc;
    }
}

// RtlCompareMemory reports the equal *prefix*, including at a mismatch in
// the last lane. Never read a partial vector past the caller's span.
inline uint32_t prefix(const uint8_t* src, const uint8_t* dst, uint32_t length) {
    uint32_t i = 0;
    for (; length - i >= 16; i += 16) {
        const auto a = _mm_loadu_si128(reinterpret_cast<const __m128i*>(src + i));
        const auto b = _mm_loadu_si128(reinterpret_cast<const __m128i*>(dst + i));
        const auto mask = 0xFFFFu ^ unsigned(_mm_movemask_epi8(_mm_cmpeq_epi8(a, b)));
        if (mask) return i + std::countr_zero(mask);
    }
    while (i < length && src[i] == dst[i]) ++i;
    return i;
}
}  // namespace gamma_system
