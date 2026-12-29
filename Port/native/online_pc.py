"""Extend the generated Windows net translation unit after pc_missing.add_services."""
from pathlib import Path


def adapt(net, one):
    impl = Path(__file__).with_suffix('.inc').read_text(encoding='utf-8-sig')
    net = one(net, 'struct Socket {\n    SOCKET s = INVALID_SOCKET;', '''struct Socket {
    SOCKET s = INVALID_SOCKET;
    WSAEVENT wsa_event = WSA_INVALID_EVENT;
    uint32_t guest_event = 0;
    uint32_t event_mask = 0;''')
    net = one(net, 'g_sockets[id] = {s, nonblocking, 0};', '''auto& sock = g_sockets[id];
    sock.s = s;
    sock.nonblocking = nonblocking;
    if (listener) {
        // Accepted sockets inherit the listener's host event. Give each
        // child a separate host record and the same guest event.
        auto it = g_sockets.find(listener);
        const Socket parent = it != g_sockets.end() ? it->second : Socket{};
        int err = SelectSocketEvent(sock, parent.guest_event, parent.event_mask);
        if (err) {
            ::closesocket(s);
            g_sockets.erase(id);
            return Fail(err);
        }
    }''')
    net = one(net, 'uint32_t AddSocket(SOCKET s, bool udp, bool nonblocking) {',
              'uint32_t AddSocket(SOCKET s, bool udp, bool nonblocking, uint32_t listener = 0) {')
    net = one(net, 'return AddSocket(s, false, k.nonblocking);',
              'return AddSocket(s, false, k.nonblocking, a[1]);')
    net = one(net, '''XAM_EXPORT(0x33, NetDll_XNetStartup) {
    Init();
    return 0;
}

XAM_EXPORT(0x34, NetDll_XNetCleanup) { return 0; }''', '')
    pump = '// completes pending receives as their datagrams arrive'
    net = one(net, pump, impl + '\n' + pump)
    net = one(net, '            for (auto& p : g_pending) {',
              '            PollSocketEvents();\n            for (auto& p : g_pending) {')
    net = one(net, 'XAM_EXPORT(0x1E, NetDll_WSACloseEvent){\n    auto ref=FromHandle(a[0]);',
              '''XAM_EXPORT(0x1E, NetDll_WSACloseEvent){
    std::lock_guard lock(g_lock);
    auto ref=FromHandle(a[0]);
    if (!ref || ref->type != ObjType::Event) { t_error = WSA_INVALID_HANDLE; return 0; }
    for (auto& [id, sock] : g_sockets) {
        if (sock.guest_event != a[0]) continue;
        if (int err = SelectSocketEvent(sock, 0, 0)) { t_error = err; return 0; }
    }''')
    net = one(net, 'if(!ref||ref->type!=ObjType::Event||!kernel::CloseHandle(a[0])){t_error=6;return 0;}',
              'if (!kernel::CloseHandle(a[0])) { t_error = WSA_INVALID_HANDLE; return 0; }')
    net = one(net, '    std::vector<ObjectRef> events;', '''    if (!a[0] || a[0] > WSA_MAXIMUM_WAIT_EVENTS) return Fail(WSAEINVAL);
    if (!NetBuffer(a[1], a[0] * 4)) return Fail(WSAEFAULT);
    { std::lock_guard lock(g_lock); PollSocketEvents(); }
    std::vector<ObjectRef> events;''')
    net = one(net, '        if (!o) {\n            t_error = kWsaInvalidHandle;',
              '        if (!o || o->type != ObjType::Event) {\n            t_error = kWsaInvalidHandle;')
    net = one(net, '        it->second.nonblocking = R32(a[3]) != 0;', '''        if (!NetBuffer(a[3], 4)) return Fail(WSAEFAULT);
        if (it->second.guest_event && !R32(a[3])) return Fail(WSAEINVAL);
        it->second.nonblocking = R32(a[3]) != 0;''')
    net = one(net, '''    std::erase_if(g_pending, [&](const PendingRecv& p) { return p.sock == a[1]; });
    ::closesocket(it->second.s);''', '''    if (::closesocket(it->second.s) == SOCKET_ERROR) return Fail(::WSAGetLastError());
    DropSocketEvent(it->second);
    std::erase_if(g_pending, [&](const PendingRecv& p) {
        if (p.sock != a[1]) return false;
        Complete(p.ovl, WSA_OPERATION_ABORTED, 0);
        return true;
    });''')
    net = one(net, '    for (auto& [id, socket] : g_sockets) ::closesocket(socket.s);',
              '''    for (auto& [id, socket] : g_sockets) {
        ::closesocket(socket.s);
        DropSocketEvent(socket);
    }''')
    return net


def _check():
    """Run after overlays. Local UDP readiness check, no connect or send."""
    import os
    import shutil
    import subprocess
    import tempfile

    def one(text, old, new):
        assert text.count(old) == 1, old
        return text.replace(old, new)

    here = Path(__file__).resolve().parent
    from gamma_workspace import build_root
    sdk = build_root() / 'build/_deps/hulk_xex_sdk-src/runtime'
    net = (here / 'out/net.cpp').read_text(encoding='utf-8-sig')
    if 'NetDll_WSAEventSelect' not in net:
        net = adapt(net, one)
    objs = (here / 'out/pc_objects.cpp').read_text(encoding='utf-8-sig')
    # Keep the actual guest handle table, event dispatcher, socket table and
    # all tested handlers. Skip the game's loader and thread registration.
    code = net[:net.index('namespace kernel {')]
    code += objs[:objs.index('// serial in WaitListHead.Flink')]
    code += objs[objs.index('void SetSignal('):objs.index('KERNEL_EXPORT(0x7F, KePulseEvent)')]
    code += objs[objs.index('int32_t SetEvent(Object& o)'):objs.index('int32_t ReleaseSemaphore(')]
    code += r'''
uint8_t test_data[4096]{};
uint8_t* g_base = test_data;
Thread* Current() { return nullptr; }
ThreadRef CurrentRef() { return {}; }
bool RunApcs(Thread&) { return false; }
void SuspendPoint() {}
}
namespace mem { bool IsCommitted(uint32_t p) { return p < sizeof(kernel::test_data); } }
#undef XAM_EXPORT
#define XAM_EXPORT(ord, name) static uint64_t gimpl_##name(const std::array<uint32_t, 10>& a)
'''
    code += net[net.index('namespace kernel {'):]
    code += r'''
#define CHECK(x) do { if (!(x)) { std::fprintf(stderr,"line %d: %s (%u, %d)\n", __LINE__, #x, t_error, ::WSAGetLastError()); return 1; } } while(0)
int main() {
    using namespace kernel;
    WSADATA data{};
    CHECK(::WSAStartup(MAKEWORD(2, 2), &data) == 0);
    CHECK(gimpl_NetDll_XNetGetOpt({1,1,128,64}) == WSANOTINITIALISED);
    for (unsigned i=0; i!=13; ++i) W8(32+i, 13+i);
    CHECK(gimpl_NetDll_XNetStartup({1,32}) == 0);
    W8(32, 12);
    CHECK(gimpl_NetDll_XNetStartup({1,32}) == WSAEINVAL);
    W32(64, 12);
    W8(141, 0xB7);
    CHECK(gimpl_NetDll_XNetGetOpt({1,1,0,64}) == WSAEMSGSIZE && R32(64)==13);
    CHECK(gimpl_NetDll_XNetGetOpt({1,1,128,64}) == 0 && R8(141)==0xB7);
    for (unsigned i=0; i!=13; ++i) CHECK(R8(128+i) == i+13);
    CHECK(gimpl_NetDll_XNetSetOpt({1,1,32,13}) == WSAEOPNOTSUPP);
    CHECK(gimpl_NetDll_XNetGetOpt({1,99,128,64}) == WSAEINVAL);
    CHECK(gimpl_NetDll_XNetGetOpt({1,1,4093,64}) == WSAEFAULT);
    CHECK(gimpl_NetDll_XNetCleanup({1})==0);
    CHECK(gimpl_NetDll_XNetGetOpt({1,1,128,64}) == WSANOTINITIALISED);
    std::memset(HostPtr(159), 0xFF, 38);
    CHECK(gimpl_NetDll_XNetGetDebugXnAddr({1,160})==1);
    for (unsigned i=160; i!=196; ++i) CHECK(R8(i)==0);
    CHECK(R8(159)==255 && R8(196)==255);
    W64(256, UINT64_MAX);
    CHECK(gimpl_XNetLogonGetMachineID({256})>>31 && R64(256)==0);
    CHECK(!gimpl_XamUserGetMembershipTierFromXUID({1}));
    CHECK(!gimpl_XamUserGetOnlineCountryFromXUID({1}));
    CHECK(gimpl_NetDll_XNetQosGetListenStats({1,0,256}) == WSAENETDOWN);
    CHECK(gimpl_NetDll_XNetTsAddrToInAddr({1,0,0,0,256}) == WSAENETDOWN);
    CHECK(gimpl_NetDll_XNetInAddrToServer({1,0,256}) == WSAEINVAL);
    const uint32_t first=gimpl_NetDll_WSACreateEvent({}), second=gimpl_NetDll_WSACreateEvent({});
    SOCKET s = ::socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
    CHECK(s != INVALID_SOCKET);
    // Windows reports FD_WRITE for a bound datagram socket. Keep it confined
    // to the local machine with an ephemeral port and do not send a packet.
    sockaddr_in local{};
    local.sin_family=AF_INET;
    local.sin_addr.s_addr=htonl(INADDR_LOOPBACK);
    CHECK(::bind(s, reinterpret_cast<sockaddr*>(&local), sizeof(local)) == 0);
    uint32_t id = AddSocket(s,true,false);
    CHECK(gimpl_NetDll_WSAEventSelect({1,0,first,FD_WRITE}) == kSocketError && t_error==WSAENOTSOCK);
    CHECK(gimpl_NetDll_WSAEventSelect({1,id,0,FD_WRITE}) == kSocketError && t_error==WSA_INVALID_HANDLE);
    CHECK(gimpl_NetDll_WSAEventSelect({1,id,first,FD_WRITE}) == 0 && Find(id).nonblocking);
    W32(320,first);
    CHECK(gimpl_NetDll_ioctlsocket({1,id,uint32_t(FIONBIO),324}) == kSocketError && t_error==WSAEINVAL);
    CHECK(::WSAWaitForMultipleEvents(1, &g_sockets[id].wsa_event, FALSE, 500, FALSE) == WSA_WAIT_EVENT_0);
    CHECK(gimpl_NetDll_WSAWaitForMultipleEvents({1,320,0,0,0}) == 0);
    CHECK(gimpl_NetDll_WSAWaitForMultipleEvents({1,320,0,0,0}) == 0);
    CHECK(gimpl_NetDll_WSAResetEvent({first}));
    CHECK(gimpl_NetDll_WSAWaitForMultipleEvents({1,320,0,0,0}) == WSA_WAIT_TIMEOUT);
    CHECK(gimpl_NetDll_WSAEventSelect({1,id,second,FD_READ})==0);
    CHECK(gimpl_NetDll_WSACloseEvent({first}) && Find(id).guest_event==second);
    CHECK(gimpl_NetDll_WSAEventSelect({1,id,0,0})==0 && !Find(id).wsa_event);
    CHECK(gimpl_NetDll_ioctlsocket({1,id,uint32_t(FIONBIO),324})==0 && !Find(id).nonblocking);
    CHECK(gimpl_NetDll_WSAEventSelect({1,id,second,FD_READ})==0);
    CHECK(gimpl_NetDll_WSACloseEvent({second}) && !Find(id).wsa_event);
    const uint32_t third=gimpl_NetDll_WSACreateEvent({});
    CHECK(gimpl_NetDll_WSAEventSelect({1,id,third,FD_READ})==0);
    CHECK(gimpl_NetDll_WSAEventSelect({1,id,third,0x80000000u})==kSocketError && t_error==WSAEINVAL);
    CHECK(Find(id).guest_event==third);
    W32(384+kOvlEvent,third);
    W32(384+kOvlStatus,kOvlPending);
    g_pending.push_back({id,384,0,0,{}});
    CHECK(gimpl_NetDll_closesocket({1,id})==0 && g_sockets.empty());
    CHECK(R32(384+kOvlStatus)==WSA_OPERATION_ABORTED && g_pending.empty());
    CHECK(Wait({FromHandle(third)},false,0,false)==0);
    CHECK(gimpl_NetDll_WSACloseEvent({third}));
    CHECK(::WSACleanup()==0);
    std::puts("PASS XNet params, debug NIC, offline results, Winsock events, cancellation and close");
}
'''
    clang = shutil.which('clang++.exe') or r'C:\Program Files\LLVM\bin\clang++.exe'
    with tempfile.TemporaryDirectory(prefix='gamma-net-') as tmp:
        exe = Path(tmp) / 'check.exe'
        subprocess.run([clang, '-std=c++20', '-O2', '-D_CRT_SECURE_NO_WARNINGS', '-fuse-ld=lld',
                        '-I', sdk, '-I', here, '-x', 'c++', '-', '-lws2_32', '-o', exe],
                       cwd=tmp, input=code.encode(), check=True, env=dict(os.environ, TEMP=tmp, TMP=tmp))
        subprocess.run([exe], cwd=tmp, check=True, timeout=8)


if __name__ == '__main__':
    _check()
