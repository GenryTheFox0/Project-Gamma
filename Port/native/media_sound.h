#pragma once
#include <cstdint>
#include <atomic>
#include <memory>
#include <string>
#include <vector>
namespace gamma_media {
// Decoded data only exists for the playing clip, in the player's process.
struct Sound {
    std::vector<int16_t> pcm;
    std::atomic<uint64_t> queued{0};
    uint64_t frames() const {return pcm.size()/2;}
};
std::shared_ptr<Sound> LoadSound(const std::string& path,unsigned channel);
void Play(std::shared_ptr<Sound> clip);
void Stop();
bool Write(float* bus,uint32_t frames);
}