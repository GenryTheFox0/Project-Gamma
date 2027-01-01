// Host services and library calls around the title's Direct3D device routines.
#pragma once
#include "test_refused_calls.hpp"

namespace hulk::xex6534 {
struct Host { bool enabled = false; bool Enabled() { return enabled; } } g_host_services;
}
PPC_FUNC(local_sub_82738BA0) { std::memset(base+uint32_t(ctx.r[3]), int(ctx.r[4]), uint32_t(ctx.r[5])); }
PPC_FUNC(sub_8260A308) { assert(!ctx.r[3]); }
