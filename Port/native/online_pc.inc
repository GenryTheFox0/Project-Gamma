// Included inside kernel's anonymous namespace, immediately before Pump().
// All socket registrations live on the owning g_sockets entry under g_lock.
// Find() returns a snapshot, so only the owning entry may release a host event.
void DropSocketEvent(Socket& sock) {
    if (sock.wsa_event != WSA_INVALID_EVENT) ::WSACloseEvent(sock.wsa_event);
    sock.wsa_event = WSA_INVALID_EVENT;
    sock.guest_event = 0;
    sock.event_mask = 0;
}

int SelectSocketEvent(Socket& sock, uint32_t guest, uint32_t mask) {
    if (mask & ~uint32_t(FD_ALL_EVENTS)) return WSAEINVAL;
    WSAEVENT next = WSA_INVALID_EVENT;
    if (mask) {
        ObjectRef ref = FromHandle(guest);
        if (!ref || ref->type != ObjType::Event) return WSA_INVALID_HANDLE;
        next = ::WSACreateEvent();
        if (next == WSA_INVALID_EVENT) return ::WSAGetLastError();
    }
    // Keep the previous subscription intact on failure. A zero mask cancels
    // the association without restoring blocking mode, just like Winsock.
    if (::WSAEventSelect(sock.s, next, long(mask)) == SOCKET_ERROR) {
        int err = ::WSAGetLastError();
        if (next != WSA_INVALID_EVENT) ::WSACloseEvent(next);
        return err;
    }
    DropSocketEvent(sock);
    if (mask) {
        sock.wsa_event = next;
        sock.guest_event = guest;
        sock.event_mask = mask;
        sock.nonblocking = true;
    }
    return 0;
}

// The host and the guest each have a manual-reset event. Enum atomically
// consumes the host record. Only WSAResetEvent resets the guest's event.
void PollSocketEvents() {
    for (auto& [id, sock] : g_sockets) {
        if (!sock.guest_event) continue;
        auto event = FromHandle(sock.guest_event);
        if (!event || event->type != ObjType::Event) {
            SelectSocketEvent(sock, 0, 0);  // also covers a generic NtClose
            continue;
        }
        if (::WSAWaitForMultipleEvents(1, &sock.wsa_event, FALSE, 0, FALSE) != WSA_WAIT_EVENT_0) continue;
        WSANETWORKEVENTS events{};
        if (::WSAEnumNetworkEvents(sock.s, sock.wsa_event, &events) == 0 &&
            (uint32_t(events.lNetworkEvents) & sock.event_mask)) kernel::SetEvent(*event);
    }
}

XAM_EXPORT(0x23, NetDll_WSAEventSelect) {
    std::lock_guard lock(g_lock);
    auto it = g_sockets.find(a[1]);
    if (it == g_sockets.end()) return Fail(WSAENOTSOCK);
    int err = SelectSocketEvent(it->second, a[2], a[3]);
    return err ? Fail(err) : 0;
}

// XNetStartupParams consists of thirteen byte-sized fields. Keep launch
// parameters per XNCALLER. No network request is needed to read the options.
struct StartupOptions {
    std::array<uint8_t, 13> bytes{13};
    bool active = false;
};
std::array<StartupOptions, 5> g_xnet_options{};

// Each use is at most 256 bytes and can span at most two guest pages.
bool NetBuffer(uint32_t address, uint32_t bytes) {
    return address && bytes && bytes <= 256 && address <= UINT32_MAX - (bytes - 1) &&
           mem::IsCommitted(address) && mem::IsCommitted(address + bytes - 1);
}

XAM_EXPORT(0x33, NetDll_XNetStartup) {
    if (!a[0] || a[0] >= g_xnet_options.size()) return WSAEINVAL;
    StartupOptions config;
    if (a[1]) {
        if (!NetBuffer(a[1], config.bytes.size())) return WSAEFAULT;
        if (R8(a[1]) != config.bytes.size()) return WSAEINVAL;
        std::memcpy(config.bytes.data(), HostPtr(a[1]), config.bytes.size());
    }
    config.active = true;
    std::lock_guard lock(g_lock);
    g_xnet_options[a[0]] = config;
    return 0;
}

XAM_EXPORT(0x34, NetDll_XNetCleanup) {
    if (!a[0] || a[0] >= g_xnet_options.size()) return WSAEINVAL;
    std::lock_guard lock(g_lock);
    g_xnet_options[a[0]] = {};
    return 0;
}

XAM_EXPORT(0x4E, NetDll_XNetGetOpt) {
    if (!a[0] || a[0] >= g_xnet_options.size() || a[1] != 1) return WSAEINVAL;
    std::lock_guard lock(g_lock);
    const auto& config = g_xnet_options[a[0]];
    if (!config.active) return WSANOTINITIALISED;
    if (!NetBuffer(a[3], 4)) return WSAEFAULT;
    const uint32_t supplied = R32(a[3]);
    const uint32_t needed = uint32_t(config.bytes.size());
    W32(a[3], needed);
    if (supplied < needed) return WSAEMSGSIZE;
    if (!NetBuffer(a[2], needed)) return WSAEFAULT;
    std::memcpy(HostPtr(a[2]), config.bytes.data(), needed);
    return 0;
}

XAM_EXPORT(0x4F, NetDll_XNetSetOpt) {
    if (!a[0] || a[0] >= g_xnet_options.size() || a[1] != 1) return WSAEINVAL;
    std::lock_guard lock(g_lock);
    // The startup snapshot is read-only. Report unsupported changes explicitly.
    return g_xnet_options[a[0]].active ? WSAEOPNOTSUPP : WSANOTINITIALISED;
}

XAM_EXPORT(0x4A, NetDll_XNetGetDebugXnAddr) {
    if (NetBuffer(a[1], kXnAddrSize)) std::memset(HostPtr(a[1]), 0, kXnAddrSize);
    return 1;  // XNET_GET_XNADDR_NONE, zero would tell the caller to keep polling
}

// Offline profiles have no Live server mappings, listener or machine login.
// XNet functions return WinSock error numbers directly, not SOCKET_ERROR.
XAM_EXPORT(0x3B, NetDll_XNetTsAddrToInAddr) {
    if (!NetBuffer(a[4], 4)) return WSAEFAULT;
    W32(a[4], 0);
    return kNetDown;
}

XAM_EXPORT(0x3D, NetDll_XNetInAddrToServer) {
    if (!NetBuffer(a[2], 4)) return WSAEFAULT;
    W32(a[2], 0);
    return WSAEINVAL;  // no matching server mapping
}

XAM_EXPORT(0x4D, NetDll_XNetQosGetListenStats) {
    if (!NetBuffer(a[2], 4)) return WSAEFAULT;
    return kNetDown;  // no listener, leave the caller's stats buffer untouched
}

XAM_EXPORT(0x135, XNetLogonGetMachineID) {
    if (!NetBuffer(a[0], 8)) return uint32_t(E_POINTER);
    W64(a[0], 0);
    return uint32_t(HRESULT_FROM_WIN32(ERROR_NOT_LOGGED_ON));
}

// These return a value in the low byte of r3 for an XUID in r3, no out pointer.
XAM_EXPORT(0x217, XamUserGetMembershipTierFromXUID) {
    constexpr uint8_t noMembership = 0;
    return noMembership;
}
XAM_EXPORT(0x218, XamUserGetOnlineCountryFromXUID) {
    constexpr uint8_t unknownCountry = 0;
    return unknownCountry;
}
