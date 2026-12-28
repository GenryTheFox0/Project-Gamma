#pragma once
#include <cstdint>
#include <array>
#include <algorithm>
#include <cstring>
namespace pc_voice {
constexpr unsigned kPacketSize=2048;
using Packet=std::array<uint8_t,kPacketSize>;
inline const uint8_t* slice(const uint8_t* raw,unsigned offset,Packet& buffer) {
    if(offset<=32||offset>=kPacketSize*8)return raw;
    const unsigned origin=32+((unsigned(raw[0]&3)<<13)|(unsigned(raw[1])<<5)|(raw[2]>>3));
    if(offset<=origin)return raw;
    // Keep stream metadata and skip count. Only the leading continuation
    // length changes in this private packet. The asset is never modified.
    std::memcpy(buffer.data(),raw,kPacketSize);
    const auto prefix=offset-32;
    buffer[0]=uint8_t((raw[0]&252)|(prefix>>13));
    buffer[1]=uint8_t(prefix>>5);
    buffer[2]=uint8_t((raw[2]&7)|((prefix&31)<<3));
    return buffer.data();
}
}
