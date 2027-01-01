// The waiting side of an overlapped XAM call: one thread and one event with handle 42.
#pragma once
#include "test_exports.hpp"
#include "xam/xam.h"

namespace kernel {
Thread* Current() { static Thread thread; return &thread; }
ObjectRef ready = std::make_shared<Object>(ObjType::Event);
ObjectRef FromHandle(uint32_t handle) { return handle == 42 ? ready : nullptr; }
int32_t SetEvent(Object& event) { return event.signal++; }
void QueueApc(Thread& thread, uint32_t fn, uint32_t rc, uint32_t length, uint32_t context) {
    thread.apcs.push_back({fn, rc, length, context});
}
}
