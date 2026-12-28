#pragma once
#include "app/app.h"
#include "core/input.h"
#include <cstdint>
namespace gamma_pc {
void Init();
void ClearKeys();
input::Pad ReadControls(int port);
void Window(void*);
bool Message(void*,uint32_t,uintptr_t,intptr_t,intptr_t*);
void Pad(int port, input::Pad& p);
bool IsMouseLookActive();
void SetMouseLookActive(bool on);
bool Sensitivity(int value);
const wchar_t* Profile();
}
extern "C" int GammaUseKeys();
