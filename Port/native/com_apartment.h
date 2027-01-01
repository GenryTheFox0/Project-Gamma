// Keeps COM open on this thread for the lifetime of the object, for the Windows image codecs.
#pragma once
#include <windows.h>
#include <objbase.h>
namespace gamma_native {
struct Apartment {
    HRESULT hr=CoInitializeEx(nullptr,COINIT_MULTITHREADED);
    ~Apartment(){if(SUCCEEDED(hr))CoUninitialize();}
};
}
