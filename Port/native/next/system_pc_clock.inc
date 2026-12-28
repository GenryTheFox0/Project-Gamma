#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>

namespace gamma_system {
// The packed fields in a title save are big endian and put the weekday
// last. Wall-clock values are UTC and already use Windows' 100 ns units.
inline bool packDate(uint32_t src, uint32_t dest) {
    using namespace kernel;
    const SYSTEMTIME fields{R16(src), R16(src + 2), 0, R16(src + 4), R16(src + 6),
                            R16(src + 8), R16(src + 10), R16(src + 12)};
    FILETIME time;
    if (fields.wSecond > 59 || !::SystemTimeToFileTime(&fields, &time)) return false;
    W64(dest, uint64_t(time.dwHighDateTime) << 32 | time.dwLowDateTime);
    return true;
}

inline bool unpackDate(uint64_t ticks, uint32_t dest) {
    using namespace kernel;
    const FILETIME time{DWORD(ticks), DWORD(ticks >> 32)};
    SYSTEMTIME fields;
    if ((ticks >> 63) || !::FileTimeToSystemTime(&time, &fields)) return false;
    W16(dest, fields.wYear);
    W16(dest + 2, fields.wMonth);
    W16(dest + 4, fields.wDay);
    W16(dest + 6, fields.wHour);
    W16(dest + 8, fields.wMinute);
    W16(dest + 10, fields.wSecond);
    W16(dest + 12, fields.wMilliseconds);
    W16(dest + 14, fields.wDayOfWeek);
    return true;
}
}  // namespace gamma_system
