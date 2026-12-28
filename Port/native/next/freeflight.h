#pragma once
#include <cstdint>
namespace gamma_camera {
struct Indicator {
    bool linked,fly,aim;
    float speed,altitude;
};
Indicator status();
void start();
void stop();
void recenter();
void tick();
void switchPanel();
bool message(uint32_t,uintptr_t,intptr_t);
}
