#include "coop/photo.h"
#include "paths.h"
#include <windows.h>
#include <wrl/client.h>
#include <wincodec.h>
#include <filesystem>
#include <cstdio>
#include <memory>
#include <cmath>

namespace photo {
using Microsoft::WRL::ComPtr;
namespace {
struct Apartment {
    HRESULT hr=CoInitializeEx(nullptr,COINIT_MULTITHREADED);
    ~Apartment(){if(SUCCEEDED(hr))CoUninitialize();}
};
}
bool Store(const unsigned char* bgra,unsigned w,unsigned h){
    if(!bgra||!w||!h||w>16384||h>16384)return false;
    Apartment apartment;
    ComPtr<IWICImagingFactory> factory;
    ComPtr<IStream> stream;
    ComPtr<IWICBitmapEncoder> encoder;
    ComPtr<IWICBitmapFrameEncode> frame;
    ComPtr<IWICBitmap> bitmap;
    if(FAILED(CoCreateInstance(CLSID_WICImagingFactory,nullptr,CLSCTX_INPROC_SERVER,IID_PPV_ARGS(&factory)))||
       FAILED(CreateStreamOnHGlobal(nullptr,TRUE,&stream))||
       FAILED(factory->CreateEncoder(GUID_ContainerFormatPng,nullptr,&encoder))||
       FAILED(encoder->Initialize(stream.Get(),WICBitmapEncoderNoCache))||
       FAILED(encoder->CreateNewFrame(&frame,nullptr))||FAILED(frame->Initialize(nullptr))||
       FAILED(frame->SetSize(w,h)))return false;
    WICPixelFormatGUID fmt=GUID_WICPixelFormat24bppBGR;
    if(FAILED(frame->SetPixelFormat(&fmt))||
       FAILED(factory->CreateBitmapFromMemory(w,h,GUID_WICPixelFormat32bppBGRA,w*4,w*h*4,
            const_cast<BYTE*>(bgra),&bitmap)))return false;
    ComPtr<IWICBitmapSource> source;
    if(FAILED(WICConvertBitmapSource(fmt,bitmap.Get(),&source))||
       FAILED(frame->WriteSource(source.Get(),nullptr))||FAILED(frame->Commit())||FAILED(encoder->Commit()))return false;
    STATSTG stat{};
    HGLOBAL data=nullptr;
    if(FAILED(stream->Stat(&stat,STATFLAG_NONAME))||!stat.cbSize.QuadPart||stat.cbSize.HighPart||
       FAILED(GetHGlobalFromStream(stream.Get(),&data))||!data)return false;
    std::error_code ec;
    auto folder=gamma_paths::home()/L"Photos";
    std::filesystem::create_directories(folder,ec);
    if(ec)return false;
    SYSTEMTIME now{};GetLocalTime(&now);
    wchar_t file[92]{};
    for(unsigned i=0;i<100;++i){
        std::swprintf(file,92,L"GAMMA_%04u-%02u-%02u_%02u-%02u-%02u_%03u_%02u.png",
          now.wYear,now.wMonth,now.wDay,now.wHour,now.wMinute,now.wSecond,now.wMilliseconds,i);
        auto path=folder/file;
        HANDLE dst=CreateFileW(path.c_str(),GENERIC_WRITE,FILE_SHARE_READ,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
        if(dst==INVALID_HANDLE_VALUE){if(GetLastError()==ERROR_FILE_EXISTS)continue;return false;}
        const void* bytes=GlobalLock(data);
        DWORD written=0;
        bool ok=bytes&&WriteFile(dst,bytes,stat.cbSize.LowPart,&written,nullptr)&&written==stat.cbSize.LowPart;
        if(bytes)GlobalUnlock(data);
        CloseHandle(dst);
        if(!ok)DeleteFileW(path.c_str());
        return ok;
    }
    return false;
}
}
