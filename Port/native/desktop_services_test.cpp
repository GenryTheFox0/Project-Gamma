// Standalone test body for desktop_services.py. No game, file IO, visible
// windows, network or account. The runner supplies the runtime's Complete().
#include <cassert>
#include <cstdio>
#include "xam/xam.h"
#include "app/app.h"
#define NOMINMAX
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
namespace kernel {
using namespace xam;
uint8_t bytes[0x20000]{};
uint8_t* g_base = bytes;
ExportFn exports[1024]{};
void RegisterExport(Library lib, uint32_t ordinal, ExportFn fn) {
    assert(lib == Library::Xam && ordinal < 1024 && !exports[ordinal]);
    exports[ordinal] = fn;
}
auto event = std::make_shared<Object>(ObjType::Event);
ObjectRef FromHandle(uint32_t h) { return h == 42 ? event : nullptr; }
int32_t SetEvent(Object& e) { return e.signal++; }
Thread* Current() { static Thread t; return &t; }
void QueueApc(Thread& t, uint32_t fn, uint32_t rc, uint32_t n, uint32_t ctx) {
    t.apcs.push_back({fn, rc, n, ctx});
}
}
namespace mem { bool IsCommitted(uint32_t p) { return p >= 0x10000 && p < sizeof(kernel::bytes); } }
namespace app { void* Window() { return reinterpret_cast<void*>(1); } }
namespace xam {
unsigned users;
void ShowUi() {}
void Notify(uint32_t id, uint32_t mask) { if (id == kNotifySigninChanged) users = mask; }
}
int lastNotice = -1, opened = 0, dialogId = 0, awards = 0;
extern "C" void GammaShowAwards() { ++awards; }
extern "C" void GammaOfflineNotice(unsigned kind) { lastNotice = int(kind); }
INT_PTR TestAnswer(const DLGTEMPLATE*, DLGPROC, LPARAM);
INT_PTR pressed;
#define IsWindow(h) TRUE
#define IsWindowVisible(h) TRUE
#define EndDialog(window, id) (pressed = id)
#define GetAsyncKeyState(key) 0
#define DialogBoxIndirectParamW(module, tpl, wnd, proc, param) TestAnswer(tpl, proc, param)
#include "desktop_services.inc"
#undef DialogBoxIndirectParamW
#undef IsWindowVisible
#undef IsWindow
#undef EndDialog
#undef GetAsyncKeyState
namespace gamma_profiles { int Status(int) noexcept { return 0; } }
namespace input { Pad HeldOnAnyControllerPad() { return {}; } }
INT_PTR TestAnswer(const DLGTEMPLATE* tpl, DLGPROC callback, LPARAM param) {
    auto& p = *reinterpret_cast<kernel::desktop::Prompt*>(param);
    assert(p.title == L"Сохранение" && p.body == L"Перезаписать?");
    assert(p.labels.size() == 2 && p.labels[0] == L"Да" && p.labels[1] == L"Нет" && p.focus == 0);
    // Exercise the real child controls and button notifications offscreen.
    // No modal loop, ShowWindow, input injection or interaction with the game.
    assert(!(tpl->style & WS_VISIBLE));
    auto window = CreateDialogIndirectParamW(GetModuleHandleW(nullptr), tpl, nullptr, callback, param);
    assert(window && !IsWindowVisible(window));
    wchar_t text[256]{};
    GetDlgItemTextW(window, 12, text, 256);
    assert(p.body == text);
    GetDlgItemTextW(window, p.first + 1, text, 256);
    assert(p.labels[1] == text);
    RECT body{}, cancel{};
    assert(GetWindowRect(GetDlgItem(window, 12), &body) && body.bottom > body.top+48);
    assert(GetWindowRect(GetDlgItem(window, IDCANCEL), &cancel) && cancel.top > body.bottom);
    pressed = 0;
    p.keyHeld = true;
    SendDlgItemMessageW(window, p.first, BM_CLICK, 0, 0);
    assert(pressed == 0);
    p.keyHeld = false;
    SendDlgItemMessageW(window, dialogId, BM_CLICK, 0, 0);
    assert(pressed == dialogId);
    DestroyWindow(window);
    ++opened;
    return pressed;
}

int main() {
    using namespace kernel;
    constexpr uint32_t sp = 0x12000, result = 0x13000, ov = 0x14000, list = 0x15000;
    auto call = [](unsigned ord, std::initializer_list<uint32_t> args) {
        assert(exports[ord]);
        PPCContext c{};
        c.r[1] = sp;
        uint32_t n = 0;
        for (auto v : args) {
            if (n < 8) c.r[n+3] = v;
            else W32(sp + 0x54 + 8*(n-8), v);
            ++n;
        }
        exports[ord](c, g_base);
        return c.r[3];
    };
    auto wide = [](uint32_t p, const wchar_t* text) {
        do { W16(p, *text); p += 2; } while (*text++);
    };
    wide(0x16000, L"Сохранение");
    wide(0x16FF8, L"Перезаписать?");
    wide(0x18000, L"Да");
    wide(0x18080, L"Нет");
    W32(list, 0x18000); W32(list+4, 0x18080);
    W32(ov+12, 42); W32(ov+16, 123); W32(ov+20, 789);
    auto checkAsync = [](uint32_t error) {
        assert(R32(ov) == error && R32(ov+4) == 0 && R32(ov+24) == error);
        assert(event->signal == 1); event->signal = 0;
        auto& queue = Current()->apcs;
        assert(queue.size() == 1 && (queue.front() == std::array<uint32_t,4>{123, error, 0, 789}));
        queue.clear();
    };
    _putenv_s("GAMMA_QA_MUTE", "1");
    assert(call(714, {0,0x16000,0x16FF8,2,list,0,0,result,0}) == ERROR_CANCELLED);
    assert(R32(result) == UINT32_MAX && !opened);
    W32(0x19000, 0xDEADC0DE);
    assert(call(732, {255,0x16000,0x16FF8,2,list,0,1,0x19000,result,ov}) == ERROR_IO_PENDING);
    checkAsync(ERROR_CANCELLED);
    assert(R32(0x19000) == 0xDEADC0DE && R32(result) == UINT32_MAX && !opened);
    _putenv_s("GAMMA_QA_MUTE", "");
    _putenv_s("GAMMA_QA", "");
    _putenv_s("GAMMA_TEST", "");
    dialogId = desktop::Prompt::first + 1;
    assert(!call(714, {0,0x16000,0x16FF8,2,list,0,0,result,0}) && R32(result) == 1);
    assert(call(732, {255,0x16000,0x16FF8,2,list,0,1,0x19000,result,ov}) == ERROR_IO_PENDING);
    checkAsync(0);
    assert(R32(result) == 1 && R32(0x19000) == 0xDEADC0DE);
    dialogId = IDCANCEL;
    assert(call(714, {0,0x16000,0x16FF8,2,list,0,0,result,0}) == ERROR_CANCELLED);
    assert(R32(result) == UINT32_MAX && opened == 3);
    assert(call(714, {0,0x16000,0x1FFFF,2,list,0,0,result,ov}) == ERROR_IO_PENDING);
    checkAsync(ERROR_INVALID_PARAMETER);
    assert(opened == 3);
    assert(!call(702, {1,0}) && users == 1 && lastNotice == -1);
    assert(call(702, {1,1}) == ERROR_NOT_CONNECTED && lastNotice == 0);
    assert(call(700, {2,0}) == ERROR_NO_SUCH_USER && lastNotice == 3);
    assert(!call(709, {0,0}) && awards == 1);
    for (unsigned ordinal : {712, 704, 706, 711, 716, 717, 718}) {
        lastNotice = -1;
        assert(call(ordinal, {}) == ERROR_NOT_CONNECTED && lastNotice >= 0);
    }
    assert(call(707, {0,0,0,0,0,0,0,0,0,0,0,0,ov}) == ERROR_IO_PENDING);
    checkAsync(ERROR_NOT_CONNECTED);
    assert(call(614, {result,0}) == ERROR_ACCESS_DENIED && R32(result) == 0);
    W32(result, 0xFFFFFFFFu);
    assert(call(614, {result,ov}) == ERROR_IO_PENDING && R32(result) == 0);
    checkAsync(ERROR_ACCESS_DENIED);
    W32(result, 0xFFFFFFFFu);
    assert(call(614, {result,0x1FFFC}) == ERROR_INVALID_PARAMETER && R32(result) == 0);
    assert(call(614, {result,result}) == ERROR_INVALID_PARAMETER && R32(result) == 0);
    for (unsigned ordinal : {618,611,471}) assert(call(ordinal, {}) == ERROR_NOT_SUPPORTED);
    puts("PASS 15 XAM slots, UIEx stack/guard, QA cancel, hidden Win32 Unicode controls, license denial, event and APC");
}
