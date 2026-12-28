#pragma once

// World-space right-handed camera. The game uses +Y up, -Z forward and
// row vectors. The adapter provides desired=original on entry. The main and
// auxiliary world passes may both call this during a single display frame.
namespace gamma_camera {
struct Pose {
    float position[3],right[3],up[3],forward[3];
};
bool overridePose(const Pose& original,Pose& desired);
bool holdWorld();
}
