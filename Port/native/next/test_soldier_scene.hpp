// One soldier with its event chain, physics component and animation manager, in two private title memories.
#pragma once
#include "test_headers.hpp"
#include "cpu/ppc_ops.h"

namespace {
constexpr unsigned first = 0x10000, event = 0x10100, chain = 0x10200, owner = 0x10300;
constexpr unsigned actor = 0x11000, render = 0x12000, vtable = 0x12100, comp = 0x13000;
constexpr unsigned rig = 0x14000, manager = 0x15000, mainNode = 0x16000, clipNode = 0x16100;
constexpr unsigned mainTrack = 0x16200, clip = 0x16300;
struct View {
    uint8_t* p;
    View(std::initializer_list<GuestRange> ranges) : p(reserveGuest(0x84000000u, ranges)) {}
    ~View() { assert(VirtualFree(p, 0, MEM_RELEASE)); }
};
void placeActor(uint8_t* p, unsigned hp, unsigned flags, unsigned ready) {
    std::memset(p+first, 0, 0x10000);
    auto word = [&](unsigned a, unsigned v) { ppc_st32(p+a, v); };
    word(event, chain); word(chain, owner); word(owner+20, actor);
    word(actor+1216, hp);
    word(actor+396, comp); word(comp+44, ready); word(comp+4, rig); word(rig+32, manager);
    word(actor+340, render); word(render, vtable); word(vtable+80, 0x800);
    p[actor+976] = uint8_t(flags);
    ppc_stf32(p+actor+84, 3.125);
}
}
