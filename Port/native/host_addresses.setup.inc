static uint8_t* Reserve() {
    if (!pcAllocate || !pcMap) {
        LOGE("PC memory: missing VirtualAlloc2 or MapViewOfFile3; Windows 10 1803 or later required");
        SetLastError(ERROR_PROC_NOT_FOUND);
        return nullptr;
    }
    HANDLE ram = CreateFileMappingW(INVALID_HANDLE_VALUE, nullptr, PAGE_READWRITE | SEC_RESERVE, 0,
                                    kPhysicalSize, nullptr);
    if (!ram) return nullptr;
    DWORD error = ERROR_NOT_ENOUGH_MEMORY;
    // Keep the old fixed hints for crash dumps. A fragmented process may
    // need the final unrestricted request instead.
    for (uint64_t hint : {0x100000000ull, 0x200000000ull, 0x300000000ull, 0ull}) {
        auto* want = hint ? reinterpret_cast<void*>(hint - kEdge) : nullptr;
        auto* claimed = VirtualAlloc(want, kSpace + 2*kEdge, MEM_RESERVE, PAGE_NOACCESS);
        if (!claimed) { error = GetLastError(); continue; }
        if (!VirtualFree(claimed, 0, MEM_RELEASE)) { error = GetLastError(); break; }
        auto* b = static_cast<uint8_t*>(claimed) + kEdge;
        if (MapSpace(b, ram)) {
            ::CloseHandle(ram); // mapped views keep the backing section alive
            return b;
        }
        error = GetLastError();
    }
    ::CloseHandle(ram);
    SetLastError(error);
    return nullptr;
}
#endif

static LONG CALLBACK OnWatchedWrite(EXCEPTION_POINTERS*);
static void EnsureRanges();
bool Init() {
    std::lock_guard<std::recursive_mutex> lock(g_lock);
    if (g_base) return true;
    auto* b = Reserve();
    if (!b) {
        LOGE("PC memory: reservation failed (Win32 %lu)", GetLastError());
        return false;
    }
    bool ready = VirtualAlloc(b+kKernelDataBase, kKernelDataSize, MEM_COMMIT, PAGE_READWRITE) != nullptr;
    if (ready) {
        try { EnsureRanges(); }
        catch (const std::bad_alloc&) { ready = false; SetLastError(ERROR_NOT_ENOUGH_MEMORY); }
    }
    if (!ready || !AddVectoredExceptionHandler(1, OnWatchedWrite)) {
        const auto error = GetLastError();
        DropInitialSpace(b);
        LOGE("PC memory: could not initialize data or write tracking (Win32 %lu)", error);
        return false;
    }
    g_base = b;
    LOGR("PC memory: VirtualAlloc2 private regions at %p, Windows stack reservations, %s", static_cast<void*>(b),
         pcRegion ? "region information" : "VirtualQuery fallback");
    return true;
}
