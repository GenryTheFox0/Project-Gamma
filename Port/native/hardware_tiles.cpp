#ifndef NOMINMAX
#define NOMINMAX
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include "xam/xam.h"
#include "title_descriptor.hpp"
#include <windows.h>
#include <wincodec.h>
#include <wrl/client.h>

namespace kernel {
namespace {
using namespace xam;
using Microsoft::WRL::ComPtr;

// HostPtr is only an address translation. A span may cross reserved pages,
// a guard or a read-only page even if the first byte is committed.
bool TileSpan(uint32_t address, uint32_t length, bool write = false) {
    const uint64_t end = uint64_t(address) + length;
    if (!address || !length || end > 0x100000000ull) return false;
    for (uint64_t at = address & ~(mem::kPage - 1); at < end; at += mem::kPage)
        if (!mem::IsCommitted(uint32_t(at))) return false;
    if (write) mem::Unwatch(address, length);
    auto p = reinterpret_cast<uintptr_t>(HostPtr(address));
    const auto limit = p + length;
    while (p < limit) {
        MEMORY_BASIC_INFORMATION info{};
        if (!VirtualQuery(reinterpret_cast<void*>(p), &info, sizeof(info)) ||
            info.State != MEM_COMMIT || (info.Protect & PAGE_GUARD)) return false;
        const DWORD writable = PAGE_READWRITE | PAGE_WRITECOPY |
                               PAGE_EXECUTE_READWRITE | PAGE_EXECUTE_WRITECOPY;
        if (!(info.Protect & (write ? writable : writable | PAGE_READONLY | PAGE_EXECUTE_READ))) return false;
        p = reinterpret_cast<uintptr_t>(info.BaseAddress) + info.RegionSize;
    }
    return true;
}

// RT_GROUP_ICON 1 is Gamma.ico from gamma.rc. Each RT_ICON contains a PNG
// at its own resolution. Use the same image as the installed executable.
std::vector<uint8_t> LocalPicture(uint32_t side) {
    const auto module = GetModuleHandleW(nullptr);
    const auto group = FindResourceW(module, MAKEINTRESOURCEW(1), MAKEINTRESOURCEW(14));
    if (!group || SizeofResource(module, group) < 6) return {};
    auto* directory = static_cast<BYTE*>(LockResource(LoadResource(module, group)));
    if (!directory) return {};
    const auto id = LookupIconIdFromDirectoryEx(directory, TRUE, side, side, LR_DEFAULTCOLOR);
    if (!id) return {};
    const auto icon = FindResourceW(module, MAKEINTRESOURCEW(id), MAKEINTRESOURCEW(3));
    if (!icon) return {};
    const auto bytes = SizeofResource(module, icon);
    const auto* png = static_cast<const BYTE*>(LockResource(LoadResource(module, icon)));
    if (!png || !bytes || bytes > (4u << 20)) return {};
    return {png, png + bytes};
}

struct TileApartment {
    HRESULT hr = CoInitializeEx(nullptr, COINIT_MULTITHREADED);
    ~TileApartment() { if (SUCCEEDED(hr)) CoUninitialize(); }
};

// Decode off the guest heap. Neither WIC nor a failed decode can leave a
// partial texture behind. Windows stores BGRA in ascending byte addresses.
bool DecodeTile(std::vector<uint8_t>& png, uint32_t side, std::vector<uint32_t>& pixels) {
    static constexpr uint8_t signature[] = {137, 80, 78, 71, 13, 10, 26, 10};
    if (png.size() < 24 || png.size() > (4u << 20) ||
        std::memcmp(png.data(), signature, sizeof(signature))) return false;
    TileApartment apartment;
    if (FAILED(apartment.hr) && apartment.hr != RPC_E_CHANGED_MODE) return false;
    ComPtr<IWICImagingFactory> factory;
    ComPtr<IWICStream> stream;
    ComPtr<IWICBitmapDecoder> decoder;
    ComPtr<IWICBitmapFrameDecode> frame;
    ComPtr<IWICFormatConverter> convert;
    ComPtr<IWICBitmapScaler> scale;
    UINT width = 0, height = 0;
    if (FAILED(CoCreateInstance(CLSID_WICImagingFactory, nullptr, CLSCTX_INPROC_SERVER,
                                IID_PPV_ARGS(&factory))) ||
        FAILED(factory->CreateStream(&stream)) ||
        FAILED(stream->InitializeFromMemory(png.data(), DWORD(png.size()))) ||
        FAILED(factory->CreateDecoderFromStream(stream.Get(), nullptr, WICDecodeMetadataCacheOnDemand, &decoder)) ||
        FAILED(decoder->GetFrame(0, &frame)) || FAILED(frame->GetSize(&width, &height)) ||
        !width || width != height || width > 1024) return false;
    IWICBitmapSource* src = frame.Get();
    if (width != side) {
        if (FAILED(factory->CreateBitmapScaler(&scale)) ||
            FAILED(scale->Initialize(src, side, side, WICBitmapInterpolationModeFant))) return false;
        src = scale.Get();
    }
    if (FAILED(factory->CreateFormatConverter(&convert)) ||
        FAILED(convert->Initialize(src, GUID_WICPixelFormat32bppBGRA, WICBitmapDitherTypeNone,
                                   nullptr, 0, WICBitmapPaletteTypeCustom))) return false;
    pixels.resize(side * side);
    return SUCCEEDED(convert->CopyPixels(nullptr, side * 4, side * side * 4,
                                         reinterpret_cast<BYTE*>(pixels.data())));
}

uint32_t ReadTile(const Args& a) {
    // Wrappers 824C51C8 / 824C51E8 / 824C5218 select achievement,
    // large/small local profile or keyed gamer picture, respectively.
    const auto kind = a[0], title = a[1], user = a[3], dest = a[4], height = a[6];
    if (kind != 0 && kind != 2 && kind != 3 && kind != 9) return ERROR_NOT_SUPPORTED;
    if (user != 0 && !(kind == 9 && user == 0xFE)) return kErrorNoSuchUser;
    if (title && title != gamma_data::active.title_id) return kErrorNotFound;
    if (a.Wide(2) > UINT32_MAX) return kErrorInvalidParameter;
    const bool local = kind == 2 || kind == 3;
    if (local && a[2]) return kErrorNotFound;
    auto png = local ? LocalPicture(kind == 2 ? 64 : 32) : AchievementImage(a[2]);
    if (png.empty()) return kErrorNotFound;
    if (png.size() < 24) return ERROR_INVALID_DATA;
    // Keyed tiles already name the desired size. A larger destination
    // must not enlarge 0x10002/0x10003 or touch the other texture rows.
    const uint32_t width = ppc_ld32(png.data() + 16);
    if (width != 32 && width != 64) return ERROR_INVALID_DATA;
    const uint32_t side = kind == 0 && height < 64 ? 32 : width;
    const uint32_t pitch = a[5] ? a[5] : side * 4;
    if (!dest || (dest & 3) || (pitch & 3) || pitch > 65536 || height > 16384) return kErrorInvalidParameter;
    if (height < side || pitch < side * 4) return kErrorInsufficientBuffer;
    const uint32_t span = (side - 1) * pitch + side * 4;
    if (a[7] && uint64_t(dest) < uint64_t(a[7]) + 28 && uint64_t(a[7]) < uint64_t(dest) + span)
        return kErrorInvalidParameter;
    std::vector<uint32_t> pixels;
    if (!DecodeTile(png, side, pixels)) return ERROR_INVALID_DATA;
    if (!TileSpan(dest, span, true)) return kErrorInvalidParameter;
    // W32 turns a little-endian BGRA word into D3DFMT_LIN_A8R8G8B8.
    // Keep pitch padding and any extra rows intact.
    for (uint32_t y = 0; y < side; ++y)
        for (uint32_t x = 0; x < side; ++x)
            W32(dest + y * pitch + x * 4, pixels[y * side + x]);
    return kErrorSuccess;
}
}  // namespace

XAM_EXPORT(0x2F5, XamReadTileToTexture) {
    if (a[7] && ((a[7] & 3) || !TileSpan(a[7], 28, true))) return xam::kErrorInvalidParameter;
    uint32_t result;
    try { result = ReadTile(a); }
    catch (...) { result = xam::kErrorFunctionFailed; }
    return xam::Complete(a[7], result);
}

XAM_EXPORT(0x30A, XamParseGamerTileKey) {
    // XUSER_DATA: BYTE type, padding, DWORD byte count, DWORD pointer.
    // The UTF-16BE key is title, large image, small image (8 hex digits each).
    const uint32_t key = a[0];
    if ((key & 3) || !TileSpan(key, 16) || R8(key) != 4) return xam::kErrorInvalidParameter;
    const uint32_t size = R32(key + 8), text = R32(key + 12);
    if (size < 48 || size > 100 || (size & 1) || (text & 1) ||
        !TileSpan(text, size) || (size > 48 && R16(text + 48))) return xam::kErrorInvalidParameter;
    uint32_t parts[3]{};
    for (unsigned i = 0; i < 24; ++i) {
        const uint16_t c = R16(text + 2 * i);
        unsigned value;
        if (c >= '0' && c <= '9') value = c - '0';
        else if (c >= 'a' && c <= 'f') value = c - 'a' + 10;
        else if (c >= 'A' && c <= 'F') value = c - 'A' + 10;
        else return xam::kErrorInvalidParameter;
        parts[i / 8] = (parts[i / 8] << 4) | value;
    }
    for (unsigned i = 1; i <= 3; ++i)
        if (a[i] && ((a[i] & 3) || !TileSpan(a[i], 4, true))) return xam::kErrorInvalidParameter;
    for (unsigned i = 1; i <= 3; ++i)
        if (a[i]) W32(a[i], parts[i - 1]);
    return xam::kErrorSuccess;
}

// 8288F5E8 passes zero. 82891508 passes a 148-byte console command stream
// descriptor on its stack. The Windows D3D12 backend has no system ring
// and cannot install or query a console stream.
KERNEL_EXPORT(0x1C8, VdQuerySystemCommandBuffer) { return kNotSupported; }
KERNEL_EXPORT(0x1D8, VdSetSystemCommandBuffer) { return kNotSupported; }

// 828B39C0 only establishes r4 = 0. No validated layout or length for r3.
// The PC XAUDIO2_PERFORMANCE_DATA structure is not an ABI substitute.
KERNEL_EXPORT(0x1FD, XAudioQueryDriverPerformance) { return static_cast<uint32_t>(E_NOTIMPL); }
}  // namespace kernel
