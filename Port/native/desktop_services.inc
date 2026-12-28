// Native system services for the single offline player. Included after xam.cpp.
#ifndef NOMINMAX
#define NOMINMAX
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#include <cstdlib>
#include <cwchar>
#include "core/input.h"
#include "profiles.h"

extern "C" void GammaShowAwards();
extern "C" void GammaOfflineNotice(unsigned kind);

namespace kernel {
namespace desktop {

enum Notice : unsigned { Live, Store, Chat, Profile, Hardware };

uint32_t Unavailable(Notice kind, uint32_t error = ERROR_NOT_CONNECTED) {
    GammaOfflineNotice(kind);
    return error;
}

bool Mapped(uint32_t address, uint32_t size) {
    if (address < mem::kVirtualBase || !size || uint64_t(address) + size > 0x100000000ull)
        return false;
    for (uint64_t page = address & ~(mem::kPage - 1); page < uint64_t(address) + size; page += mem::kPage)
        if (!mem::IsCommitted(uint32_t(page))) return false;
    return true;
}

bool ValidCompletion(uint32_t address) {
    return !address || (!(address & 3) && Mapped(address, 0x1C));
}

bool StackAvailable(const Args& a, uint32_t last) {
    uint32_t stack = uint32_t(a.ctx.r[1]);
    return !(stack & 3) && Mapped(stack, kFirstStackArg + (last-kRegisterArgs)*kStackSlot + 4);
}

bool ReadLabel(uint32_t address, size_t limit, std::wstring& text) {
    if (!address || (address & 1)) return false;
    for (size_t i = 0; i <= limit; ++i) {
        if ((!i || !(address % mem::kPage)) && !Mapped(address, 2)) return false;
        wchar_t ch = wchar_t(R16(address));
        if (!ch) return true;
        text.push_back(ch);
        address += 2;
    }
    return false; // never offer a truncated choice or an incomplete warning
}

bool Interactive(HWND owner) {
    if (std::getenv("GAMMA_QA_MUTE") || std::getenv("GAMMA_QA") || std::getenv("GAMMA_TEST"))
        return false;
    const wchar_t* command = GetCommandLineW();
    return !std::wcsstr(command, L"--prepare-pc-data") && !std::wcsstr(command, L"--test") &&
           !std::wcsstr(command, L"--qa") && owner && IsWindow(owner) && IsWindowVisible(owner);
}

// DialogBox owns a private message loop. It can be opened from a title thread
// even when that thread is responsible for submitting the next frame.
struct Prompt {
    std::wstring title = L"Project GAMMA", body;
    std::vector<std::wstring> labels;
    unsigned focus = 0;
    uint16_t held = 0;
    bool keyHeld = false;
    static constexpr int first = 100;
    static constexpr int maxChoices = 8;

    static bool ConfirmHeld() {
        return ((GetAsyncKeyState(VK_RETURN) | GetAsyncKeyState(VK_SPACE)) & 0x8000) != 0;
    }

    bool Init(HWND window) {
        SetWindowTextW(window, title.c_str());
        HFONT font = static_cast<HFONT>(GetStockObject(DEFAULT_GUI_FONT));
        RECT area{};
        GetClientRect(window, &area);
        const int rows = int(labels.size()) + 1;
        const int gap = 6;
        const int height = std::clamp(int(area.bottom) / (rows + 4), 28, 44);
        const int bodyHeight = int(area.bottom) - 24 - rows * (height + gap);
        auto add = [&](const wchar_t* cls, const wchar_t* text, DWORD style, int y, int h, int id) {
            HWND control = CreateWindowExW(0, cls, text, WS_CHILD | WS_VISIBLE | style,
                                           12, y, area.right - 24, h, window,
                                           reinterpret_cast<HMENU>(INT_PTR(id)), GetModuleHandleW(nullptr), nullptr);
            if (control) SendMessageW(control, WM_SETFONT, WPARAM(font), TRUE);
            return control;
        };
        if (!add(L"EDIT", body.c_str(), ES_MULTILINE | ES_READONLY | WS_VSCROLL | ES_AUTOVSCROLL,
                 12, bodyHeight, 12)) return false;
        for (int i = 0; i < rows; ++i) {
            bool cancel = i == rows - 1;
            auto text = cancel ? (std::getenv("GAMMA_ENGLISH") ? L"Cancel (Esc)" : L"Отмена (Esc)")
                               : labels[i].c_str();
            if (!add(L"BUTTON", text, WS_TABSTOP | BS_MULTILINE | (i == int(focus) ? BS_DEFPUSHBUTTON : BS_PUSHBUTTON),
                     12 + bodyHeight + gap + i * (height + gap), height, cancel ? IDCANCEL : first + i))
                return false;
        }
        held = input::HeldOnAnyControllerPad().buttons;
        keyHeld = ConfirmHeld();
        if (!SetTimer(window, 1, 25, nullptr)) return false;
        SendMessageW(window, DM_SETDEFID, first + focus, 0);
        SetFocus(GetDlgItem(window, first + focus));
        return true;
    }

    void Poll(HWND window) {
        if (!ConfirmHeld()) keyHeld = false;
        const uint16_t buttons = input::HeldOnAnyControllerPad().buttons;
        const uint16_t press = buttons & ~held;
        held = buttons;
        if (GetForegroundWindow() != window) return;
        if (press & input::kB) EndDialog(window, IDCANCEL);
        else if (press & (input::kDpadUp | input::kDpadLeft)) SendMessageW(window, WM_NEXTDLGCTL, TRUE, FALSE);
        else if (press & (input::kDpadDown | input::kDpadRight)) SendMessageW(window, WM_NEXTDLGCTL, FALSE, FALSE);
        else if (press & input::kA) {
            auto target = GetFocus();
            if (target && GetParent(target) == window) SendMessageW(target, BM_CLICK, 0, 0);
        }
    }

    static INT_PTR CALLBACK OnMessage(HWND window, UINT msg, WPARAM wp, LPARAM lp) {
        auto self = reinterpret_cast<Prompt*>(GetWindowLongPtrW(window, DWLP_USER));
        if (msg == WM_INITDIALOG) {
            SetWindowLongPtrW(window, DWLP_USER, lp);
            if (!reinterpret_cast<Prompt*>(lp)->Init(window)) EndDialog(window, -1);
            return FALSE;
        }
        if (!self) return FALSE;
        if (msg == WM_TIMER) { self->Poll(window); return TRUE; }
        if (msg == WM_CLOSE || (msg == WM_COMMAND && LOWORD(wp) == IDCANCEL)) {
            EndDialog(window, IDCANCEL);
            return TRUE;
        }
        if (msg == WM_COMMAND && HIWORD(wp) == BN_CLICKED && LOWORD(wp) >= first &&
            LOWORD(wp) < first + self->labels.size()) {
            if (!self->keyHeld) EndDialog(window, LOWORD(wp));
            return TRUE;
        }
        return FALSE;
    }

    uint32_t Run(HWND owner, uint32_t result) {
        struct alignas(4) BlankDialog { DLGTEMPLATE header; WORD menu, cls, caption; } dlg{};
        dlg.header.style = WS_POPUP | WS_CAPTION | WS_SYSMENU | DS_MODALFRAME | DS_CENTER | DS_SETFOREGROUND;
        dlg.header.cx = 265;
        dlg.header.cy = short(94 + 21 * (labels.size() + 1));
        auto id = DialogBoxIndirectParamW(GetModuleHandleW(nullptr), &dlg.header, owner, OnMessage, LPARAM(this));
        if (id == -1) return kErrorFunctionFailed;
        if (id < first || size_t(id - first) >= labels.size()) return ERROR_CANCELLED;
        W32(result, uint32_t(id - first));
        return kErrorSuccess;
    }
};

uint32_t Message(const Args& a, bool extended) {
    // At 824C5CD0 XShowMessageBoxUI forwards r10 and stack+54. In
    // 824C5E30 the Ex call uses r10 for an additional parameter, then
    // stack+54 for MESSAGEBOX_RESULT and stack+5C for XOVERLAPPED.
    if (!StackAvailable(a, extended ? 9 : 8)) return kErrorInvalidParameter;
    const uint32_t result = a[extended ? 8 : 7], completion = a[extended ? 9 : 8];
    if (!ValidCompletion(completion)) return kErrorInvalidParameter;
    auto done = [=](uint32_t status) { return Complete(completion, status); };
    if (!Mapped(result, 4) || (result & 3)) return done(kErrorInvalidParameter);
    W32(result, UINT32_MAX);
    uint32_t count = a[3];
    if (!count || count > Prompt::maxChoices || !Mapped(a[4], count * 4)) return done(kErrorInvalidParameter);
    HWND owner = static_cast<HWND>(app::Window());
    if (!Interactive(owner)) return done(ERROR_CANCELLED);
    Prompt prompt;
    if (a[1]) {
        prompt.title.clear();
        if (!ReadLabel(a[1], 256, prompt.title)) return done(kErrorInvalidParameter);
        if (prompt.title.empty()) prompt.title = L"Project GAMMA";
    }
    if (!ReadLabel(a[2], 8192, prompt.body)) return done(kErrorInvalidParameter);
    // The title uses LF. A standard multiline Win32 edit expects CRLF.
    for (size_t i = 0; i < prompt.body.size(); ++i)
        if (prompt.body[i] == L'\n' && (!i || prompt.body[i-1] != L'\r'))
            prompt.body.insert(i++, 1, L'\r');
    prompt.focus = a[5] < count ? a[5] : 0;
    prompt.labels.resize(count);
    for (uint32_t i = 0; i < count; ++i) {
        auto& label = prompt.labels[i];
        if (!ReadLabel(R32(a[4] + i*4), 128, label) || label.empty()) return done(kErrorInvalidParameter);
        for (size_t j = 0; (j = label.find(L'&', j)) != std::wstring::npos; j += 2)
            label.insert(j, 1, L'&');
    }
    static std::mutex guard;
    std::unique_lock lock(guard, std::try_to_lock);
    if (!lock) return done(ERROR_BUSY);
    Notify(kNotifyUi, 1);
    auto status = prompt.Run(owner, result);
    Notify(kNotifyUi, 0);
    return done(status);
}
} // namespace desktop

uint32_t GammaLocalSignIn(uint32_t panes, uint32_t flags) {
    // A profile is selected and locked by gamma_profiles::Begin before boot.
    // The title has a single local user at index 0. No second profile or Live
    // identity is created on demand.
    if (flags & 1u) return desktop::Unavailable(desktop::Live);
    if (panes > 1 || gamma_profiles::active < 1 || gamma_profiles::active > gamma_profiles::count ||
        gamma_profiles::Status(gamma_profiles::active) < 0)
        return desktop::Unavailable(desktop::Profile, kErrorNoSuchUser);
    ShowUi();
    Notify(kNotifySigninChanged, 1);
    return kErrorSuccess;
}

XAM_EXPORT(0x2BC, XamShowSigninUI)  { return GammaLocalSignIn(a[0], a[1]); }
XAM_EXPORT(0x2BE, XamShowSigninUIp) { return GammaLocalSignIn(a[0], a[1]); }
XAM_EXPORT(0x2CA, XamShowMessageBoxUI)   { return desktop::Message(a, false); }
XAM_EXPORT(0x2DC, XamShowMessageBoxUIEx) { return desktop::Message(a, true); }
XAM_EXPORT(0x2C5, XamShowAchievementsUI) {
    if (a[0] && a[0] != kUserIndexNone) return desktop::Unavailable(desktop::Profile, kErrorNoSuchUser);
    GammaShowAwards();
    ShowUi();
    return kErrorSuccess;
}

XAM_EXPORT(0x2BF, XamShowFriendsUI)          { return desktop::Unavailable(desktop::Live); }
XAM_EXPORT(0x2C6, XamShowPlayerReviewUI)     { return desktop::Unavailable(desktop::Live); }
XAM_EXPORT(0x2D5, XamShowGamerCardUIForXUID) { return desktop::Unavailable(desktop::Live); }
XAM_EXPORT(0x2C8, XamShowPlayersUI)          { return desktop::Unavailable(desktop::Live); }
XAM_EXPORT(0x2C0, XamShowMessagesUI)         { return desktop::Unavailable(desktop::Chat); }
XAM_EXPORT(0x2C2, XamShowQuickChatUI)        { return desktop::Unavailable(desktop::Chat); }
XAM_EXPORT(0x2C7, XamShowMarketplaceUI)      { return desktop::Unavailable(desktop::Store); }
XAM_EXPORT(0x2CC, XamShowMessageComposeUI)   { return desktop::Unavailable(desktop::Chat); }
XAM_EXPORT(0x2CD, XamShowGameInviteUI)       { return desktop::Unavailable(desktop::Chat); }
XAM_EXPORT(0x2CE, XamShowFriendRequestUI)    { return desktop::Unavailable(desktop::Chat); }
XAM_EXPORT(0x2C3, XamShowVoiceMailUI) {
    // 824C5C60 forwards the last public argument (r9) at stack+0x74.
    if (!desktop::StackAvailable(a, 12)) return kErrorInvalidParameter;
    const uint32_t completion = a[12];
    if (!desktop::ValidCompletion(completion)) return kErrorInvalidParameter;
    return Complete(completion, desktop::Unavailable(desktop::Chat));
}

XAM_EXPORT(0x266, XamContentGetLicenseMask) {
    bool validMask = !(a[0] & 3) && desktop::Mapped(a[0], 4);
    if (validMask) W32(a[0], 0);
    if (!desktop::ValidCompletion(a[1])) return kErrorInvalidParameter;
    if (!validMask) return Complete(a[1], kErrorInvalidParameter);
    if (a[1] && a[0] - a[1] < 0x1Cu) return kErrorInvalidParameter;
    return Complete(a[1], desktop::Unavailable(desktop::Store, ERROR_ACCESS_DENIED));
}
// No installation or launch operation was accepted. Report failure directly,
// without opening packages, starting another process or claiming IO_PENDING.
XAM_EXPORT(0x26A, XamContentInstall)     { return desktop::Unavailable(desktop::Store, ERROR_NOT_SUPPORTED); }
XAM_EXPORT(0x263, XamContentLaunchImage) { return desktop::Unavailable(desktop::Store, ERROR_NOT_SUPPORTED); }
XAM_EXPORT(0x1D7, Refresh) {
    // 824C5D98 sends a tiled texture descriptor and surface for the Guide
    // banner, or null to clear it. Neither pointer is an XOVERLAPPED.
    return desktop::Unavailable(desktop::Hardware, ERROR_NOT_SUPPORTED);
}
} // namespace kernel
