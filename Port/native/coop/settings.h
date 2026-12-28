#pragma once
#include <cstdint>
#include <array>
namespace gamma_menu {
bool Fullscreen();
void ToggleWindow();
uint32_t Fps();
uint32_t Filter();
uint32_t Height();
bool Sync();
void Init();
bool Step(int index,int dir);
bool TakeRequest();
std::array<int,11> Read();
bool Restart();
bool Bind(int index,unsigned key);
bool RestoreKeys();
bool SelectProfile(int id);
bool Visible();
bool Key(uint32_t msg,uintptr_t wp,intptr_t lp);


bool MuteInput();
float AudioGain();
}
