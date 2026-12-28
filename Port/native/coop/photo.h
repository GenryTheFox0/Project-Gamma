#pragma once
#include <cstdint>
namespace photo {
struct Settings {
    float zoom=1, panX=0, panY=0, ev=0, contrast=1, saturation=1, warmth=0, vignette=0;
};
Settings Get();
struct Panel {float left,top,scale;};
Panel Layout(float w,float h);
Settings Preset(unsigned i);
bool Visible();
bool Active();
bool Supported();
bool Message(uint32_t msg,uintptr_t wp,intptr_t lp);
void Draw(bool russian);
void Saved(bool ok);
bool Take();
bool Clean();
void InitFonts();
void Render(double fps);
bool SuppressInput();
bool Store(const unsigned char* bgra,unsigned w,unsigned h);
void Reset();
}
