#pragma once
#include <cstdint>
#include <functional>
namespace gamma_awards {
bool Active() noexcept;
bool MuteInput() noexcept;
bool Message(uint32_t,uintptr_t,intptr_t);
void Reset();
using Icon = std::function<uintptr_t(uint32_t)>;
void Render(const Icon&);
}
extern "C" void GammaShowAwards();
extern "C" void GammaAskExit();
extern "C" void GammaOfflineNotice(unsigned kind);
