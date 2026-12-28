#pragma once
#include <algorithm>
#include <cmath>

namespace gamma_look {
// Each raw count is consumed once. The Xbox camera still receives two signed axes.
inline int axis(int counts,int percent,int minimum=0) noexcept {
    if(!counts)return 0;
    const double scale=std::clamp(percent,25,400)*7.0;
    const int floor=std::clamp(minimum,0,12000);
    const int speed=int(std::min(32767.,floor+std::abs(double(counts))*scale*(32767.-floor)/32767.));
    return counts<0?-speed:speed;
}
}
