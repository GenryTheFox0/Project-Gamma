#pragma once

// Developer trace for the main PPC context of this executable only. Enable
// with GAMMA_NATIVE16_DIAG=1 in a test build. No dumps or file uploads.
#include <thread>
#include <chrono>
#include <cstdlib>

namespace gamma16 {
template<class Ref>
void TraceGuest(Ref main) {
    if (!std::getenv("GAMMA_NATIVE16_DIAG")) return;
    std::thread([main] {
        for (int n=0; n<2; ++n) {
            std::this_thread::sleep_for(std::chrono::milliseconds(n == 0 ? 55000 : 5000));
            CONTEXT cpu{};
            cpu.ContextFlags = CONTEXT_CONTROL;
            HANDLE thread = main->host;
            if (!thread || WaitForSingleObject(thread,0)!=WAIT_TIMEOUT) return;
            if (SuspendThread(thread)==DWORD(-1)) return;
            // Do not call logging, allocation or the guest while sampled.
            const bool alive = WaitForSingleObject(thread,0)==WAIT_TIMEOUT;
            bool valid = alive && GetThreadContext(thread,&cpu);
            uint32_t lr=0, ctr=0, sp=0, arg=0;
            uint32_t returns[6]={};
            if (alive && main->ctx) {
                lr = uint32_t(main->ctx->lr);
                ctr = uint32_t(main->ctx->ctr);
                sp = uint32_t(main->ctx->r[1]);
                arg = uint32_t(main->ctx->r[3]);
                uint32_t walk=sp;
                for (auto& site:returns) {
                    if (walk<mem::kStackBase || walk>=main->stack_top || (walk&3u)) break;
                    const uint32_t next=kernel::R32(walk);
                    if (next<=walk || next>main->stack_top || (next&3u)) break;
                    site=kernel::R32(next-8);
                    walk=next;
                }
            }
            ResumeThread(thread);
            if (!valid) return;
            const auto mod = uintptr_t(GetModuleHandleW(nullptr));
            const auto rva = cpu.Rip-mod;
            LOGR("Native16: %02X host +%llX LR=%08X CTR=%08X SP=%08X R3=%08X returns %08X %08X %08X %08X %08X %08X",
                 main->id,rva<0x10000000 ? rva : 0ull,lr,ctr,sp,arg,returns[0],returns[1],returns[2],returns[3],returns[4],returns[5]);
        }
    }).detach();
}
} // namespace gamma16
